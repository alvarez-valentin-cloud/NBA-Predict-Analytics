"""Modelos activos y sus métricas (validación, test y live)."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.database import queries as Q
from backend.deps import get_db
from backend.schemas.data import ModelMetricsResponse, ModelOut
from backend.services import evaluation as E

router = APIRouter(prefix="/model", tags=["modelos"])


@router.get("/info", response_model=list[ModelOut], summary="Modelos activos")
def info(db: Session = Depends(get_db)):
    return Q.active_models(db)


@router.get("/metrics", response_model=ModelMetricsResponse, summary="Métricas del modelo activo",
            description="split: validation (selección), test (temporadas nunca vistas) o live (predicciones "
                        "guardadas contra resultados reales).")
def metrics(name: Literal["games", "players"] = "games",
            split: Literal["validation", "test", "live"] | None = None, db: Session = Depends(get_db)):
    model = next((m for m in Q.active_models(db) if m["name"] == name), None)
    if model is None:
        raise HTTPException(404, f"No hay un modelo '{name}' activo registrado. Ejecuta el cargador de la base.")
    return ModelMetricsResponse(model=model, metrics=Q.model_metrics(db, name, split))


TargetName = Literal["WIN", "MARGIN", "TOTAL", "HOME_PTS", "AWAY_PTS", "PTS", "REB", "AST", "PRA"]


def _check_target(name: str, target: str) -> None:
    if target not in E.TARGETS[name]:
        raise HTTPException(422, f"Para '{name}' el objetivo debe ser uno de: {', '.join(E.TARGETS[name])}.")


@router.get("/test-predictions", summary="Predicción frente a valor real (test, muestra)",
            description="Muestra aleatoria reproducible de las predicciones de test (temporadas nunca vistas). "
                        "Para WIN, 'predicted' es la probabilidad de victoria local y 'actual' 1 o 0.")
def test_predictions(name: Literal["games", "players"] = "players", target: TargetName = "PTS",
                     limit: int = Query(1500, ge=10, le=5000)):
    _check_target(name, target)
    try:
        return E.predictions_vs_actual(name, target, limit)
    except FileNotFoundError as exc:
        raise HTTPException(503, str(exc))


@router.get("/performance", summary="Evolución mensual del rendimiento en test",
            description="WIN: accuracy y Brier por mes. Regresión: MAE y RMSE por mes.")
def performance(name: Literal["games", "players"] = "games", target: TargetName = "WIN"):
    _check_target(name, target)
    try:
        return E.performance_by_month(name, target)
    except FileNotFoundError as exc:
        raise HTTPException(503, str(exc))


@router.get("/calibration", summary="Tabla de calibración en test",
            description="Probabilidad predicha frente a frecuencia observada por tramos. games: victoria local. "
                        "players: P(superar la línea) para la estadística indicada.")
def calibration(name: Literal["games", "players"] = "games",
                stat: Literal["PTS", "REB", "AST", "PRA"] = "PTS", db: Session = Depends(get_db)):
    metrics = Q.active_model_metrics_json(db, name)
    if not metrics:
        raise HTTPException(404, f"No hay un modelo '{name}' activo registrado.")
    if name == "games":
        return metrics["test"]["calibration_table"]
    return metrics["test_probability_calibration"][stat]["calibration"]
