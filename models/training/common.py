"""
models/training/common.py
Carga de datos, filtros, candidatos de modelos y utilidades compartidas.
"""
from __future__ import annotations

import json
import time
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import (GradientBoostingClassifier, GradientBoostingRegressor,
                              HistGradientBoostingClassifier, HistGradientBoostingRegressor,
                              RandomForestClassifier, RandomForestRegressor)
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

SEED = 42
FEATURES_DIR = Path("data/features")
SAVED_DIR = Path("models/saved")

MIN_PRIOR_GAMES = 5          # el jugador debe tener historial previo
ROTATION_MIN_L10 = 10.0      # solo jugadores de rotación (>= 10 min de promedio en los últimos 10)

HGB_DEFAULT = dict(learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=100, l2_regularization=1.0,
                   early_stopping=True, validation_fraction=0.1, n_iter_no_change=20, random_state=SEED)
HGB_GRID = [
    dict(learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=100, l2_regularization=1.0),
    dict(learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=200, l2_regularization=1.0),
    dict(learning_rate=0.10, max_leaf_nodes=15, min_samples_leaf=100, l2_regularization=0.0),
    dict(learning_rate=0.03, max_leaf_nodes=63, min_samples_leaf=300, l2_regularization=2.0),
]
SLOW_MODELS = {"random_forest", "gradient_boosting"}


@contextmanager
def timer(label: str):
    start = time.time()
    print(f"-> {label} ...", flush=True)
    yield
    print(f"   listo en {time.time() - start:.0f}s", flush=True)


# ----------------------------------------------------------------------------- datos
def load_catalog() -> dict:
    path = FEATURES_DIR / "feature_catalog.json"
    if not path.exists():
        raise SystemExit("Falta data/features/feature_catalog.json. Ejecuta antes: python -m etl.load")
    return json.loads(path.read_text(encoding="utf-8"))


def load_features(name: str) -> pd.DataFrame:
    path = FEATURES_DIR / f"{name}.parquet"
    if not path.exists():
        raise SystemExit(f"Falta {path}. Ejecuta antes: python -m etl.load")
    return pd.read_parquet(path)


def prepare_games(gf: pd.DataFrame) -> pd.DataFrame:
    """Solo temporada regular (los playoffs tienen otra dinámica)."""
    return gf[gf["SEASON_TYPE"] == "Regular Season"].reset_index(drop=True)


def prepare_players(pf: pd.DataFrame) -> pd.DataFrame:
    keep = ((pf["SEASON_TYPE"] == "Regular Season") & (pf["PRIOR_GAMES"] >= MIN_PRIOR_GAMES)
            & (pf["MIN_L10"] >= ROTATION_MIN_L10))
    return pf[keep].reset_index(drop=True)


def split_frames(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    out = {k: df[df["SPLIT"] == k].reset_index(drop=True) for k in ("train", "val", "test", "live")}
    for k in ("train", "val", "test"):
        if out[k].empty:
            raise SystemExit(f"El conjunto '{k}' está vacío. Revisa la partición temporal.")
    return out


def subsample(df: pd.DataFrame, n: int | None) -> pd.DataFrame:
    if n is None or len(df) <= n:
        return df
    return df.sample(n=n, random_state=SEED).sort_values("GAME_DATE").reset_index(drop=True)


# ----------------------------------------------------------------------------- candidatos
def regressor_candidates(hgb_params: dict | None = None, fast: bool = False) -> dict:
    hgb = {**HGB_DEFAULT, **(hgb_params or {})}
    return {
        "random_forest": make_pipeline(SimpleImputer(strategy="median"), RandomForestRegressor(
            n_estimators=60 if fast else 150, min_samples_leaf=20, max_features=0.5, n_jobs=-1, random_state=SEED)),
        "gradient_boosting": make_pipeline(SimpleImputer(strategy="median"), GradientBoostingRegressor(
            n_estimators=60 if fast else 150, max_depth=3, learning_rate=0.08, subsample=0.8, random_state=SEED)),
        "hist_gradient_boosting": HistGradientBoostingRegressor(max_iter=150 if fast else 400, **hgb),
    }


def game_regressor_candidates() -> dict:
    return {
        "ridge": make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=50.0)),
        "random_forest": make_pipeline(SimpleImputer(strategy="median"), RandomForestRegressor(
            n_estimators=200, min_samples_leaf=30, max_features=0.4, n_jobs=-1, random_state=SEED)),
        "hist_gradient_boosting": HistGradientBoostingRegressor(
            max_iter=300, learning_rate=0.03, max_leaf_nodes=15, min_samples_leaf=50, l2_regularization=2.0,
            early_stopping=True, validation_fraction=0.1, n_iter_no_change=20, random_state=SEED),
    }


def classifier_candidates() -> dict:
    return {
        "logistic_regression": make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                             LogisticRegression(C=0.3, max_iter=3000)),
        "random_forest": make_pipeline(SimpleImputer(strategy="median"), RandomForestClassifier(
            n_estimators=300, min_samples_leaf=30, max_features="sqrt", n_jobs=-1, random_state=SEED)),
        "gradient_boosting": make_pipeline(SimpleImputer(strategy="median"), GradientBoostingClassifier(
            n_estimators=200, max_depth=2, learning_rate=0.05, subsample=0.8, random_state=SEED)),
        "hist_gradient_boosting": HistGradientBoostingClassifier(
            max_iter=300, learning_rate=0.03, max_leaf_nodes=15, min_samples_leaf=100, l2_regularization=2.0,
            early_stopping=True, validation_fraction=0.1, n_iter_no_change=20, random_state=SEED),
    }


# ----------------------------------------------------------------------------- ajuste de hiperparámetros
def walk_forward_rmse(make_est, df: pd.DataFrame, feats: list[str], target: str, n_folds: int = 3) -> float:
    """Validación cruzada temporal por temporadas: entrena con las anteriores, valida en la siguiente."""
    seasons = sorted(df["SEASON"].unique())
    n_folds = min(n_folds, len(seasons) - 1)
    scores = []
    for s in seasons[-n_folds:]:
        tr, va = df[df["SEASON"] < s], df[df["SEASON"] == s]
        est = make_est().fit(tr[feats], tr[target])
        scores.append(float(np.sqrt(np.mean((va[target].to_numpy() - est.predict(va[feats])) ** 2))))
    return float(np.mean(scores))


def tune_hgb(df_train: pd.DataFrame, feats: list[str], target: str, fast: bool = False) -> dict:
    best, best_score = None, np.inf
    for params in HGB_GRID:
        score = walk_forward_rmse(
            lambda p=params: HistGradientBoostingRegressor(max_iter=150 if fast else 400, **{**HGB_DEFAULT, **p}),
            df_train, feats, target)
        print(f"     {params} -> RMSE CV temporal {score:.4f}", flush=True)
        if score < best_score:
            best, best_score = params, score
    return best
