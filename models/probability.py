"""
models/probability.py
Distribuciones predictivas para estadísticas de jugadores y calibración de probabilidades.

Fundamento matemático
---------------------
Puntos, rebotes y asistencias son conteos no negativos con más variabilidad que un Poisson.
Se modelan con una Binomial Negativa (NB2) cuya media es la predicción del modelo de ML:

        Var(Y) = mu + alpha * mu^2

  * alpha se estima con residuos FUERA DE MUESTRA. Versión global (método de momentos):
        alpha = sum((y - mu)^2 - mu) / sum(mu^2)
  * Dispersión dependiente del nivel (por defecto): una sola alpha no sirve igual para
    estrellas y jugadores de rotación (los de media baja son relativamente más volátiles).
    Se ajusta alpha por máxima verosimilitud en tramos (cuantiles) de la media proyectada y se
    interpola linealmente en escala log(mu) / log(alpha); fuera del rango se usa el tramo extremo.
  * Recalibración del PIT (Kuleshov et al., 2018): la NB2 ata varianza y asimetría, así que al
    acertar las colas su mediana queda algo baja. Se corrige la CDF con una función monótona G
    ajustada con el PIT de validación:  F_cal(y) = G(F_NB(y)). Si la NB ya estuviera calibrada,
    G sería la identidad. Cuantiles: F_NB^-1(G^-1(q)).
  * Para PRA = PTS + REB + AST se simula con una cópula gaussiana: las tres estadísticas
    comparten la correlación observada en los residuos, así que la suma no se subestima.
  * P(superar), P(quedar por debajo) y P(igualar) salen de la distribución, no se inventan.
"""
from __future__ import annotations

import numpy as np
from scipy import optimize, stats
from sklearn.linear_model import LogisticRegression

STATS = ("PTS", "REB", "AST")


ALPHA_MIN, ALPHA_MAX = 1e-3, 5.0


def nb_params(mu, alpha):
    """Parámetros (n, p) de scipy.stats.nbinom para media mu y dispersión alpha (escalar o array)."""
    mu = np.maximum(np.asarray(mu, dtype=float), 1e-3)
    n = 1.0 / np.asarray(alpha, dtype=float)
    return n, n / (n + mu)


def fit_alpha(mu, y) -> float:
    mu = np.maximum(np.asarray(mu, dtype=float), 1e-3)
    y = np.asarray(y, dtype=float)
    alpha = np.sum((y - mu) ** 2 - mu) / np.sum(mu ** 2)
    return float(np.clip(alpha, ALPHA_MIN, ALPHA_MAX))


def fit_alpha_mle(mu, y) -> float:
    """alpha por máxima verosimilitud de la NB2 con la media fija (más fiel en las colas que momentos)."""
    mu = np.maximum(np.asarray(mu, dtype=float), 1e-3)
    y = np.asarray(y, dtype=float)

    def nll(log_a):
        return -stats.nbinom.logpmf(y, *nb_params(mu, np.exp(log_a))).sum()

    res = optimize.minimize_scalar(nll, bounds=(np.log(ALPHA_MIN), np.log(ALPHA_MAX)), method="bounded")
    return float(np.exp(res.x))


def fit_alpha_curve(mu, y, n_bins: int = 8, min_bin: int = 500) -> dict | None:
    """
    alpha por tramos de la media proyectada (cuantiles). Devuelve {"centers", "alphas", "counts"}
    o None si no hay datos suficientes para al menos dos tramos.
    """
    mu = np.asarray(mu, dtype=float)
    y = np.asarray(y, dtype=float)
    n_bins = int(min(n_bins, len(mu) // max(min_bin, 1)))
    if n_bins < 2:
        return None
    edges = np.unique(np.quantile(mu, np.linspace(0, 1, n_bins + 1)))
    idx = np.clip(np.searchsorted(edges, mu, side="right") - 1, 0, len(edges) - 2)
    centers, alphas, counts = [], [], []
    for b in range(len(edges) - 1):
        k = idx == b
        if k.sum() < min_bin:
            continue
        centers.append(float(np.median(mu[k])))
        alphas.append(fit_alpha_mle(mu[k], y[k]))
        counts.append(int(k.sum()))
    if len(centers) < 2:
        return None
    return {"centers": centers, "alphas": alphas, "counts": counts}


def alpha_from_curve(curve: dict, mu):
    """Interpolación lineal en log-log; constante fuera del rango ajustado."""
    log_mu = np.log(np.maximum(np.asarray(mu, dtype=float), 1e-3))
    return np.exp(np.interp(log_mu, np.log(curve["centers"]), np.log(curve["alphas"])))


PIT_GRID = np.linspace(0.0, 1.0, 201)


def fit_pit_map(u) -> list[float]:
    """G en la malla PIT_GRID: G(x) = P(PIT <= x), estrictamente creciente, G(0)=0 y G(1)=1."""
    u = np.sort(np.asarray(u, dtype=float))
    g = np.searchsorted(u, PIT_GRID, side="right") / len(u)
    g = 0.999 * g + 0.001 * PIT_GRID              # mezcla mínima con la identidad: estrictamente creciente
    g[0], g[-1] = 0.0, 1.0
    return g.tolist()


def probs_from_nb(mu, alpha, line):
    """
    (P(Y > línea), P(Y < línea), P(Y = línea)). Con líneas tipo 25.5 el empate es imposible;
    con líneas enteras (25) sí existe y se reporta aparte. Las tres suman 1.
    """
    n, p = nb_params(mu, alpha)
    line = np.asarray(line, dtype=float)
    is_int = np.isclose(line, np.round(line))
    k = np.floor(line + 1e-9)
    cdf_k = stats.nbinom.cdf(k, n, p)
    pmf_k = stats.nbinom.pmf(k, n, p)
    exact = np.where(is_int, pmf_k, 0.0)
    under = np.where(is_int, cdf_k - pmf_k, cdf_k)
    over = 1.0 - cdf_k
    return over, under, exact


class PropDistribution:
    """Distribución predictiva conjunta de PTS, REB y AST dada la media de cada una."""

    def __init__(self, alphas: dict, corr: np.ndarray, n_obs: int = 0, curves: dict | None = None,
                 pit_maps: dict | None = None):
        self.alphas = alphas          # alpha global por estadística (referencia y respaldo)
        self.corr = corr
        self.n_obs = n_obs
        self.curves = curves or {}    # alpha por nivel: {stat: {"centers", "alphas", "counts"}}
        self.pit_maps = pit_maps or {}  # recalibración G por estadística (valores en PIT_GRID)

    @classmethod
    def fit(cls, mu, y, seed: int = 0, by_level: bool = True, recalibrate: bool = True, n_bins: int = 8,
            min_bin: int = 500) -> "PropDistribution":
        """
        mu y y: DataFrames con columnas PTS, REB, AST (predicciones y valores reales, fuera de muestra).
        by_level=True ajusta alpha por tramos de la media; False usa una sola alpha (método de momentos).
        recalibrate=True ajusta la recalibración G del PIT. by_level=False y recalibrate=False = versión original.
        """
        # flujo aleatorio propio (derivado de seed) para que el ruido del PIT no coincida con otros
        # generadores creados con la misma semilla (p. ej., el que simuló los datos en las pruebas)
        rng = np.random.default_rng([seed, 20261205])
        alphas, curves, maps, scores = {}, {}, {}, []
        for s in STATS:
            m, obs = np.asarray(mu[s], dtype=float), np.asarray(y[s], dtype=float)
            alphas[s] = fit_alpha(m, obs)
            if by_level:
                curve = fit_alpha_curve(m, obs, n_bins=n_bins, min_bin=min_bin)
                if curve is not None:
                    curves[s] = curve
            u = cls(alphas, None, curves=curves).pit(s, m, obs, seed=rng)   # PIT aleatorizado (sin G)
            if recalibrate:
                maps[s] = fit_pit_map(u)
                u = np.interp(u, PIT_GRID, maps[s])
            scores.append(stats.norm.ppf(np.clip(u, 1e-6, 1 - 1e-6)))
        corr = np.corrcoef(np.vstack(scores))
        return cls(alphas, corr, n_obs=len(y), curves=curves, pit_maps=maps)

    # ------------------------------------------------------------------ recalibración G
    def _gmap(self, stat: str):
        return getattr(self, "pit_maps", {}).get(stat)      # getattr: compatibilidad con modelos antiguos

    def _g(self, stat: str, x):
        g = self._gmap(stat)
        return x if g is None else np.interp(x, PIT_GRID, g)

    def _ginv(self, stat: str, q):
        g = self._gmap(stat)
        return q if g is None else np.interp(q, g, PIT_GRID)

    def cdf(self, stat: str, mu, k):
        """P(Y <= k) calibrada."""
        n, p = self._nb(stat, mu)
        return self._g(stat, stats.nbinom.cdf(k, n, p))

    def alpha(self, stat: str, mu):
        """alpha para cada media mu: curva por nivel si existe; si no, la alpha global."""
        curve = getattr(self, "curves", {}).get(stat)       # getattr: compatibilidad con modelos antiguos
        if curve is None:
            return np.full(np.shape(np.atleast_1d(mu)), self.alphas[stat], dtype=float)
        return alpha_from_curve(curve, np.atleast_1d(mu))

    def _nb(self, stat: str, mu):
        mu = np.atleast_1d(np.asarray(mu, dtype=float))
        return nb_params(mu, self.alpha(stat, mu))

    def probs(self, stat: str, mu, line):
        """(P(Y > línea), P(Y < línea), P(Y = línea)); el empate solo existe con líneas enteras."""
        mu = np.atleast_1d(np.asarray(mu, dtype=float))
        if self._gmap(stat) is None:
            return probs_from_nb(mu, self.alpha(stat, mu), line)
        line = np.asarray(line, dtype=float)
        is_int = np.isclose(line, np.round(line))
        k = np.floor(line + 1e-9)
        cdf_k, cdf_prev = self.cdf(stat, mu, k), self.cdf(stat, mu, k - 1)
        exact = np.where(is_int, cdf_k - cdf_prev, 0.0)
        under = np.where(is_int, cdf_prev, cdf_k)
        return 1.0 - cdf_k, under, exact

    def quantile(self, stat: str, mu, q: float):
        n, p = self._nb(stat, mu)
        return stats.nbinom.ppf(self._ginv(stat, q), n, p)

    def pit(self, stat: str, mu, y, seed=None):
        """PIT aleatorizado (calibrado si hay G): uniforme(0, 1) si la distribución está bien calibrada."""
        rng = np.random.default_rng(seed)
        n, p = self._nb(stat, mu)
        y = np.asarray(y, dtype=float)
        lower = stats.nbinom.cdf(y - 1, n, p)
        u = lower + rng.random(len(y)) * stats.nbinom.pmf(y, n, p)
        return self._g(stat, u)

    def summary(self) -> dict:
        """Dispersión y recalibración en formato serializable (para metrics_players.json)."""
        out = {}
        for s in STATS:
            g = self._gmap(s)
            out[s] = {"alpha_global": float(self.alphas[s]), "curve": getattr(self, "curves", {}).get(s),
                      "pit_map_deciles": None if g is None else
                      {f"{x:.1f}": round(float(np.interp(x, PIT_GRID, g)), 4) for x in np.linspace(0, 1, 11)}}
        return out

    def simulate(self, mu_pts, mu_reb, mu_ast, n_sims: int = 10000, seed=None) -> dict:
        """Monte Carlo conjunto. Devuelve arrays (jugadores, simulaciones) para PTS, REB, AST y PRA."""
        rng = np.random.default_rng(seed)
        mus = [np.atleast_1d(np.asarray(m, dtype=float)) for m in (mu_pts, mu_reb, mu_ast)]
        z = rng.multivariate_normal(np.zeros(3), self.corr, size=(len(mus[0]), n_sims))
        u = np.clip(stats.norm.cdf(z), 1e-9, 1 - 1e-9)
        out = {}
        for i, s in enumerate(STATS):
            n, p = self._nb(s, mus[i])
            out[s] = stats.nbinom.ppf(self._ginv(s, u[:, :, i]), n[:, None], p[:, None])
        out["PRA"] = out["PTS"] + out["REB"] + out["AST"]
        return out

    @staticmethod
    def probs_from_samples(samples, line):
        """(P(superar), P(por debajo), P(igual)) a partir de simulaciones (última dimensión)."""
        samples = np.asarray(samples)
        return ((samples > line).mean(axis=-1), (samples < line).mean(axis=-1),
                (samples == line).mean(axis=-1))


class PlattCalibrator:
    """Calibración de Platt: regresión logística sobre logit(p). Estable con pocos datos."""

    @staticmethod
    def _logit(p):
        p = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
        return np.log(p / (1 - p)).reshape(-1, 1)

    def fit(self, p, y) -> "PlattCalibrator":
        self.model = LogisticRegression(C=1e6, max_iter=1000).fit(self._logit(p), np.asarray(y))
        return self

    def predict(self, p):
        return self.model.predict_proba(self._logit(p))[:, 1]
