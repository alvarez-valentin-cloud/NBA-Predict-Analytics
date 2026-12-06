"""
models/evaluation/metrics.py
Métricas de regresión, clasificación y calibración de probabilidades.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import (accuracy_score, brier_score_loss, f1_score, log_loss, mean_absolute_error,
                             mean_squared_error, precision_score, r2_score, recall_score, roc_auc_score)

from models.probability import STATS


def regression_metrics(y, pred) -> dict:
    return {"mae": float(mean_absolute_error(y, pred)),
            "rmse": float(np.sqrt(mean_squared_error(y, pred))),
            "r2": float(r2_score(y, pred))}


def classification_metrics(y, proba, threshold: float = 0.5) -> dict:
    y = np.asarray(y).astype(int)
    proba = np.clip(np.asarray(proba, dtype=float), 1e-6, 1 - 1e-6)
    pred = (proba >= threshold).astype(int)
    return {"accuracy": float(accuracy_score(y, pred)),
            "precision": float(precision_score(y, pred, zero_division=0)),
            "recall": float(recall_score(y, pred, zero_division=0)),
            "f1": float(f1_score(y, pred, zero_division=0)),
            "roc_auc": float(roc_auc_score(y, proba)),
            "brier": float(brier_score_loss(y, proba)),
            "log_loss": float(log_loss(y, proba, labels=[0, 1]))}


def calibration_table(y, p, bins: int = 10) -> list[dict]:
    """Tabla de fiabilidad: probabilidad predicha vs frecuencia observada por intervalo."""
    df = pd.DataFrame({"y": np.asarray(y, dtype=float), "p": np.asarray(p, dtype=float)})
    df["bin"] = pd.cut(df["p"], np.linspace(0, 1, bins + 1), include_lowest=True)
    g = df.groupby("bin", observed=True).agg(n=("y", "size"), predicted=("p", "mean"), observed=("y", "mean"))
    return [{"bin": str(i), "n": int(r.n), "predicted": float(r.predicted), "observed": float(r.observed)}
            for i, r in g.iterrows()]


def expected_calibration_error(y, p, bins: int = 10) -> float:
    rows = calibration_table(y, p, bins)
    total = sum(r["n"] for r in rows)
    return float(sum(r["n"] / total * abs(r["observed"] - r["predicted"]) for r in rows))


def _prob_report(p, o, bins: int = 10) -> dict:
    base = float(np.mean(o))
    return {"n_cases": int(len(o)),
            "brier": float(np.mean((p - o) ** 2)),
            "brier_climatology": base * (1 - base),     # referencia: predecir siempre la tasa base
            "ece": expected_calibration_error(o, p, bins),
            "calibration": calibration_table(o, p, bins)}


def _coverage_by_level(mu, u, n_groups: int = 5) -> list[dict]:
    """Cobertura PIT del 80% por quintil de la media proyectada (¿sirve igual para todos los niveles?)."""
    df = pd.DataFrame({"mu": np.asarray(mu, dtype=float), "inside": (u >= 0.1) & (u <= 0.9)})
    df["g"] = pd.qcut(df["mu"], n_groups, duplicates="drop")
    g = df.groupby("g", observed=True).agg(n=("inside", "size"), mu=("mu", "mean"), coverage=("inside", "mean"))
    return [{"range": str(i), "n": int(r.n), "mean_mu": float(r.mu), "coverage_80_pit": float(r.coverage)}
            for i, r in g.iterrows()]


def evaluate_prop_calibration(dist, mu: pd.DataFrame, y: pd.DataFrame, rel=(0.8, 1.0, 1.2),
                              pra_rows: int = 2000, pra_sims: int = 1500, seed: int = 0) -> dict:
    """
    Evalúa en datos NO vistos las probabilidades de 'superar la línea' que genera la distribución.
    Para cada jugador-partido se prueban varias líneas (cerca y lejos de la media) del tipo X.5.
    Cobertura del intervalo central del 80% (tres lecturas complementarias):
      * coverage_80: fracción de valores reales dentro de [q10, q90] (extremos incluidos).
      * coverage_80_nominal: lo que la propia distribución espera de ese intervalo. Con conteos
        enteros es MAYOR que 0.80 (sobre todo en medias bajas), así que coverage_80 se compara con esta.
      * coverage_80_pit: fracción de PIT aleatorizado en [0.1, 0.9]; debe ser ~0.80 si está calibrada.
    """
    out = {}
    for s in STATS:
        m, obs = mu[s].to_numpy(dtype=float), y[s].to_numpy(dtype=float)
        ps, os_ = [], []
        for r in rel:
            line = np.floor(m * r) + 0.5
            over, _, _ = dist.probs(s, m, line)
            ps.append(over)
            os_.append((obs > line).astype(float))
        report = _prob_report(np.concatenate(ps), np.concatenate(os_))
        lo, hi = dist.quantile(s, m, 0.10), dist.quantile(s, m, 0.90)
        report["coverage_80"] = float(np.mean((obs >= lo) & (obs <= hi)))
        report["coverage_80_nominal"] = float(np.mean(dist.cdf(s, m, hi) - dist.cdf(s, m, lo - 1)))
        u = dist.pit(s, m, obs, seed=seed)
        report["coverage_80_pit"] = float(np.mean((u >= 0.1) & (u <= 0.9)))
        report["coverage_80_pit_by_level"] = _coverage_by_level(m, u)
        out[s] = report

    # PRA: Monte Carlo conjunto sobre una muestra de filas (es costoso)
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(mu), size=min(pra_rows, len(mu)), replace=False)
    sims = dist.simulate(mu["PTS"].to_numpy()[idx], mu["REB"].to_numpy()[idx], mu["AST"].to_numpy()[idx],
                         n_sims=pra_sims, seed=seed)
    mu_pra = mu[list(STATS)].to_numpy().sum(axis=1)[idx]
    y_pra = y[list(STATS)].to_numpy().sum(axis=1)[idx]
    ps, os_ = [], []
    for r in rel:
        line = np.floor(mu_pra * r) + 0.5
        ps.append((sims["PRA"] > line[:, None]).mean(axis=1))
        os_.append((y_pra > line).astype(float))
    report = _prob_report(np.concatenate(ps), np.concatenate(os_))
    lo, hi = np.quantile(sims["PRA"], 0.10, axis=1), np.quantile(sims["PRA"], 0.90, axis=1)
    report["coverage_80"] = float(np.mean((y_pra >= lo) & (y_pra <= hi)))
    pra = sims["PRA"]
    report["coverage_80_nominal"] = float(np.mean(((pra >= lo[:, None]) & (pra <= hi[:, None])).mean(axis=1)))
    u = (pra < y_pra[:, None]).mean(axis=1) + rng.random(len(y_pra)) * (pra == y_pra[:, None]).mean(axis=1)
    report["coverage_80_pit"] = float(np.mean((u >= 0.1) & (u <= 0.9)))
    report["coverage_80_pit_by_level"] = _coverage_by_level(mu_pra, u)
    out["PRA"] = report
    return out
