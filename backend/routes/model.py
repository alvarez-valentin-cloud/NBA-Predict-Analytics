"""Modelos activos y sus métricas (validación, test y live)."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database import queries as Q
from backend.deps import get_db
from backend.schemas.data import ModelMetricsResponse, ModelOut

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
