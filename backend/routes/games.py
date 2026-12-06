"""Próximos partidos con su predicción guardada más reciente."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.database import queries as Q
from backend.deps import get_db
from backend.schemas.data import GamesResponse
from models.inference import DISCLAIMER

router = APIRouter(tags=["partidos"])


@router.get("/games", response_model=GamesResponse, summary="Próximos partidos",
            description="Partidos no terminados entre start y start + days - 1, con la predicción más reciente "
                        "guardada (campos nulos si aún no hay).")
def games(start: date | None = Query(None, description="Por defecto, hoy (fecha del servidor)"),
          days: int = Query(3, ge=1, le=14), db: Session = Depends(get_db)):
    start = start or date.today()
    return GamesResponse(start=start, days=days, games=Q.upcoming_games(db, start, days), disclaimer=DISCLAIMER)
