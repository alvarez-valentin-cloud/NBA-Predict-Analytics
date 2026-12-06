"""Dependencias compartidas de la API."""
from __future__ import annotations

from collections.abc import Iterator

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from backend.database.session import session_scope
from backend.services.predictor import Predictor


def get_db() -> Iterator[Session]:
    with session_scope() as s:
        yield s


def get_predictor(request: Request) -> Predictor:
    predictor = getattr(request.app.state, "predictor", None)
    if predictor is None:
        detail = getattr(request.app.state, "predictor_error", None) or "Modelos no cargados."
        raise HTTPException(status_code=503, detail=f"Predicción no disponible: {detail}")
    return predictor
