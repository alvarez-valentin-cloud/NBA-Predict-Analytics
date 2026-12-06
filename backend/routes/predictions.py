"""Predicciones guardadas: jugadores de la última corrida e historial contra resultados reales."""
from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.database import queries as Q
from backend.deps import get_db
from backend.schemas.data import HistoryResponse, HistorySummary, PlayerPredictionsResponse
from models.inference import DISCLAIMER

router = APIRouter(prefix="/predictions", tags=["predicciones guardadas"])


@router.get("/players", response_model=PlayerPredictionsResponse,
            summary="Proyecciones de jugadores de la corrida más reciente de cada partido")
def player_predictions(game_id: str | None = None, player_id: int | None = None,
                       stat: Literal["PTS", "REB", "AST", "PRA"] | None = None, db: Session = Depends(get_db)):
    return PlayerPredictionsResponse(
        predictions=Q.latest_player_predictions(db, game_id=game_id, player_id=player_id, stat=stat),
        disclaimer=DISCLAIMER)


@router.get("/history", response_model=HistoryResponse, summary="Predicciones anteriores contra el resultado",
            description="Para cada partido terminado, la última predicción hecha con datos anteriores al día del "
                        "partido. correct = ganó el favorito. El resumen usa todas las filas devueltas.")
def history(start: date | None = None, end: date | None = None, team_id: int | None = None,
            limit: int = Query(200, ge=1, le=2000), db: Session = Depends(get_db)):
    rows = Q.prediction_history(db, start=start, end=end, team_id=team_id, limit=limit)
    n = len(rows)
    summary = HistorySummary(n_games=n)
    if n:
        summary.accuracy = sum(r["correct"] for r in rows) / n
        summary.brier = sum((r["p_home_win"] - (r["home_pts"] > r["away_pts"])) ** 2 for r in rows) / n
    return HistoryResponse(summary=summary, games=rows)
