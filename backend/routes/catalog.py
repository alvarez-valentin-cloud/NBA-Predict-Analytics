"""Equipos y jugadores."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.database import queries as Q
from backend.deps import get_db
from backend.schemas.data import Averages, PlayerGameOut, PlayerOut, PlayerStatsOut, TeamOut

router = APIRouter(tags=["equipos y jugadores"])


@router.get("/teams", response_model=list[TeamOut], summary="Lista de equipos")
def teams(db: Session = Depends(get_db)):
    return Q.list_teams(db)


@router.get("/teams/{team_id}/stats", summary="Partidos recientes de un equipo")
def team_stats(team_id: int, season: str | None = Query(None, examples=["2026-27"]),
               last_n: int = Query(10, ge=1, le=100), db: Session = Depends(get_db)):
    if not any(t["team_id"] == team_id for t in Q.list_teams(db)):
        raise HTTPException(404, f"No existe el equipo {team_id}.")
    return Q.team_game_log(db, team_id, season=season, last_n=last_n)


@router.get("/players", response_model=list[PlayerOut], summary="Buscar jugadores",
            description="Búsqueda por nombre sin distinguir acentos ni mayúsculas ('jokic' encuentra 'Jokić').")
def players(name: str | None = Query(None, min_length=2, max_length=60), season: str | None = None,
            limit: int = Query(50, ge=1, le=500), db: Session = Depends(get_db)):
    return Q.search_players(db, name=name, season=season, limit=limit)


def _avg(rows: list[dict]) -> Averages:
    def mean(key):
        vals = [r[key] for r in rows if r.get(key) is not None]
        return sum(vals) / len(vals) if vals else None
    return Averages(games=len(rows), minutes=mean("minutes"), pts=mean("pts"), reb=mean("reb"),
                    ast=mean("ast"), pra=mean("pra"))


@router.get("/players/{player_id}/stats", response_model=PlayerStatsOut,
            summary="Estadísticas de un jugador por partido y promedios (últimos 5, últimos 10, temporada)")
def player_stats(player_id: int, season: str | None = Query(None, examples=["2026-27"]),
                 db: Session = Depends(get_db)):
    player = Q.get_player(db, player_id)
    if player is None:
        raise HTTPException(404, f"No existe el jugador {player_id}.")
    if season is None:
        last = Q.player_game_log(db, player_id, last_n=1)
        season = last[0]["season"] if last else None
    games = Q.player_game_log(db, player_id, season=season) if season else []
    return PlayerStatsOut(
        player_id=player_id, full_name=player["full_name"], season=season,
        averages={"last5": _avg(games[:5]), "last10": _avg(games[:10]), "season": _avg(games)},
        games=[PlayerGameOut.model_validate(g) for g in games])
