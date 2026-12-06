"""
models/probability.py
Distribuciones predictivas para estadísticas de jugadores y calibración de probabilidades.

Fundamento matemático
---------------------
Puntos, rebotes y asistencias son conteos no negativos con más variabilidad que un Poisson.
Se modelan con una Binomial Negativa (NB2) cuya media es la predicción del modelo de ML:

        Var(Y) = mu + alpha * mu^2

  * alpha se estima por método de momentos con residuos FUERA DE MUESTRA:
        alpha = sum((y - mu)^2 - mu) / sum(mu^2)
  * Para PRA = PTS + REB + AST se simula con una cópula gaussiana: las tres estadísticas
    comparten la correlación observada en los residuos, así que la suma no se subestima.
  * P(superar), P(quedar por debajo) y P(igualar) salen de la distribución, no se inventan.
"""
from __future__ import annotations

import numpy as np
from scipy import stats
from sklearn.linear_model import LogisticRegression

STATS = ("PTS", "REB", "AST")


def nb_params(mu, alpha: float):
    """Parámetros (n, p) de scipy.stats.nbinom para media mu y dispersión alpha."""
    mu = np.maximum(np.asarray(mu, dtype=float), 1e-3)
    n = 1.0 / alpha
    return n, n / (n + mu)


def fit_alpha(mu, y) -> float:
    mu = np.maximum(np.asarray(mu, dtype=float), 1e-3)
    y = np.asarray(y, dtype=float)
    alpha = np.sum((y - mu) ** 2 - mu) / np.sum(mu ** 2)
    return float(np.clip(alpha, 1e-3, 5.0))


def probs_from_nb(mu, alpha: float, line):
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

    def __init__(self, alphas: dict, corr: np.ndarray, n_obs: int = 0):
        self.alphas = alphas
        self.corr = corr
        self.n_obs = n_obs

    @classmethod
    def fit(cls, mu, y, seed: int = 0) -> "PropDistribution":
        """mu y y: DataFrames con columnas PTS, REB, AST (predicciones y valores reales, fuera de muestra)."""
        rng = np.random.default_rng(seed)
        alphas, scores = {}, []
        for s in STATS:
            m, obs = np.asarray(mu[s], dtype=float), np.asarray(y[s], dtype=float)
            alphas[s] = fit_alpha(m, obs)
            n, p = nb_params(m, alphas[s])
            upper = stats.nbinom.cdf(obs, n, p)
            lower = stats.nbinom.cdf(obs - 1, n, p)
            u = lower + rng.random(len(obs)) * (upper - lower)      # PIT aleatorizado (datos discretos)
            scores.append(stats.norm.ppf(np.clip(u, 1e-6, 1 - 1e-6)))
        corr = np.corrcoef(np.vstack(scores))
        return cls(alphas, corr, n_obs=len(y))

    def probs(self, stat: str, mu, line):
        return probs_from_nb(mu, self.alphas[stat], line)

    def quantile(self, stat: str, mu, q: float):
        n, p = nb_params(mu, self.alphas[stat])
        return stats.nbinom.ppf(q, n, p)

    def simulate(self, mu_pts, mu_reb, mu_ast, n_sims: int = 10000, seed=None) -> dict:
        """Monte Carlo conjunto. Devuelve arrays (jugadores, simulaciones) para PTS, REB, AST y PRA."""
        rng = np.random.default_rng(seed)
        mus = [np.atleast_1d(np.asarray(m, dtype=float)) for m in (mu_pts, mu_reb, mu_ast)]
        z = rng.multivariate_normal(np.zeros(3), self.corr, size=(len(mus[0]), n_sims))
        u = np.clip(stats.norm.cdf(z), 1e-9, 1 - 1e-9)
        out = {}
        for i, s in enumerate(STATS):
            n, p = nb_params(mus[i], self.alphas[s])
            out[s] = stats.nbinom.ppf(u[:, :, i], n, p[:, None])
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
