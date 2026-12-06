"""
Datos de evaluación para el dashboard a partir de las predicciones de TEST guardadas al entrenar
(models/saved/test_predictions_*.parquet: temporadas nunca vistas por el modelo).
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

SAVED = Path("models/saved")
TARGETS = {"games": ["WIN", "MARGIN", "TOTAL", "HOME_PTS", "AWAY_PTS"],
           "players": ["PTS", "REB", "AST", "PRA"]}


@lru_cache(maxsize=2)
def _load(name: str, mtime: float) -> pd.DataFrame:
    df = pd.read_parquet(SAVED / f"test_predictions_{name}.parquet")
    df["GAME_DATE"] = pd.to_datetime(df["GAME_DATE"])
    return df


def load(name: str) -> pd.DataFrame:
    path = SAVED / f"test_predictions_{name}.parquet"
    if not path.exists():
        raise FileNotFoundError(f"Falta {path}")
    return _load(name, path.stat().st_mtime)  # se recarga si el archivo cambia (reentrenamiento)


def _columns(df: pd.DataFrame, name: str, target: str) -> tuple[pd.Series, pd.Series]:
    if name == "games" and target == "WIN":
        return df["HOME_WIN"].astype(float), df["P_HOME"]
    return df[target].astype(float), df[f"{target}_PRED"]


def predictions_vs_actual(name: str, target: str, limit: int = 1500, seed: int = 0) -> dict:
    """Muestra aleatoria reproducible de (real, predicho) en test."""
    df = load(name)
    actual, pred = _columns(df, name, target)
    sample = df.assign(actual=actual, predicted=pred).sample(n=min(limit, len(df)), random_state=seed)
    cols = ["GAME_DATE", "actual", "predicted"] + (["PLAYER_NAME"] if "PLAYER_NAME" in df else
                                                    ["HOME_ABBR", "AWAY_ABBR"])
    rows = sample[cols].rename(columns=str.lower).sort_values("game_date")
    rows["game_date"] = rows["game_date"].dt.date
    return {"n_total": int(len(df)), "rows": rows.to_dict("records")}


def performance_by_month(name: str, target: str) -> list[dict]:
    """Métricas por mes en test: accuracy y Brier (victoria) o MAE y RMSE (regresión)."""
    df = load(name)
    actual, pred = _columns(df, name, target)
    d = pd.DataFrame({"month": df["GAME_DATE"].dt.to_period("M").dt.to_timestamp(), "y": actual, "p": pred})
    out = []
    for month, g in d.groupby("month"):
        row = {"month": month.date(), "n": int(len(g))}
        if name == "games" and target == "WIN":
            row["accuracy"] = float(((g["p"] >= 0.5) == (g["y"] == 1)).mean())
            row["brier"] = float(np.mean((g["p"] - g["y"]) ** 2))
        else:
            err = g["y"] - g["p"]
            row["mae"] = float(err.abs().mean())
            row["rmse"] = float(np.sqrt(np.mean(err ** 2)))
        out.append(row)
    return out
