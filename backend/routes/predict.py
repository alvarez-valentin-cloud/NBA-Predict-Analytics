"""Predicción a pedido con los modelos serializados (no usa la base de datos)."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends

from backend.deps import get_predictor
from backend.schemas.predict import (GamePredictionOut, GameRequest, PlayerPredictionOut, PlayerRequest,
                                     PRAPredictionOut, PRARequest, PredictionMeta, ProbabilityOut,
                                     ProbabilityRequest)
from backend.services.predictor import GameSpec, Predictor
from models.inference import DISCLAIMER

router = APIRouter(prefix="/predict", tags=["predicción"])

ERRORS = {404: {"description": "Equipo, jugador o partido inexistente"},
          422: {"description": "Petición inválida o imposible de predecir (partido pasado, jugador fuera del "
                               "dominio del modelo, etc.)"},
          503: {"description": "Modelos o datos no cargados"}}


def _meta(p: Predictor) -> PredictionMeta:
    info = p.info()
    return PredictionMeta(generated_at=datetime.now(timezone.utc), data_as_of=info["data_as_of"],
                          season=info["season"], disclaimer=DISCLAIMER)


@router.post("/game", response_model=GamePredictionOut, responses=ERRORS, summary="Predecir un partido",
             description="Probabilidad de victoria (calibrada), margen, total y marcador proyectado.")
def predict_game(req: GameRequest, p: Predictor = Depends(get_predictor)):
    out = p.predict_game(GameSpec(**req.model_dump()))
    return GamePredictionOut(**out, meta=_meta(p))


@router.post("/player", response_model=PlayerPredictionOut, responses=ERRORS,
             summary="Proyección individual (PTS, REB, AST y PRA)",
             description="Media, cuantiles 10/50/90 y probabilidades de superar la línea (por defecto la "
                         "proyección redondeada a X.5) para un partido futuro.")
def predict_player(req: PlayerRequest, p: Predictor = Depends(get_predictor)):
    out = p.predict_player(req.player_id, lines=req.lines, **req.game_kwargs())
    return PlayerPredictionOut(**out, meta=_meta(p))


@router.post("/pra", response_model=PRAPredictionOut, responses=ERRORS, summary="Proyección de PRA",
             description="PRA = PTS + REB + AST con simulación Monte Carlo conjunta (cópula gaussiana), que "
                         "respeta la correlación entre las tres estadísticas.")
def predict_pra(req: PRARequest, p: Predictor = Depends(get_predictor)):
    out = p.predict_player(req.player_id, lines=None if req.line is None else {"PRA": req.line},
                           **req.game_kwargs())
    proj = out["projections"]
    return PRAPredictionOut(
        player_id=out["player_id"], player_name=out["player_name"], team_abbr=out["team_abbr"],
        opponent_abbr=out["opponent_abbr"], is_home=out["is_home"], game_date=out["game_date"], pra=proj["PRA"],
        components={s: proj[s]["mean"] for s in ("PTS", "REB", "AST")}, warnings=out["warnings"], meta=_meta(p))


@router.post("/probability", response_model=ProbabilityOut, responses=ERRORS,
             summary="Probabilidad de superar una línea",
             description="Con player_id usa la proyección del modelo; con mean, la distribución calibrada para esa "
                         "media. include_distribution devuelve P(valor) para dibujar el histograma.")
def predict_probability(req: ProbabilityRequest, p: Predictor = Depends(get_predictor)):
    game = {} if req.player_id is None else {"game_id": req.game_id, "opponent_team_id": req.opponent_team_id,
                                             "is_home": req.is_home, "game_date": req.game_date}
    out = p.probability(req.stat, req.line, player_id=req.player_id, mean=req.mean,
                        include_distribution=req.include_distribution, **game)
    return ProbabilityOut(**out, meta=_meta(p))
