"""Esquemas de entrada y salida de los endpoints de predicción (POST /predict/...)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

Stat = Literal["PTS", "REB", "AST", "PRA"]
LINE = Field(ge=0, le=150, description="Línea a evaluar; con X.5 no hay empate, con enteros sí (p_push)")


class GameRequest(BaseModel):
    """Un partido del calendario (game_id) o un cruce hipotético (local, visitante y fecha)."""
    game_id: str | None = Field(None, examples=["0022601205"])
    home_team_id: int | None = None
    away_team_id: int | None = None
    game_date: date | None = None

    @model_validator(mode="after")
    def _one_way(self):
        custom = (self.home_team_id, self.away_team_id, self.game_date)
        if self.game_id and any(v is not None for v in custom):
            raise ValueError("Usa game_id o bien home_team_id, away_team_id y game_date, no ambos.")
        if not self.game_id and any(v is None for v in custom):
            raise ValueError("Indica game_id o bien home_team_id, away_team_id y game_date.")
        return self


class PlayerGameFields(BaseModel):
    """El partido del jugador: game_id del calendario, o rival, localía y fecha (equipo = el de su último partido)."""
    player_id: int = Field(examples=[203999])
    game_id: str | None = None
    opponent_team_id: int | None = None
    is_home: bool | None = None
    game_date: date | None = None

    @model_validator(mode="after")
    def _one_way(self):
        custom = (self.opponent_team_id, self.is_home, self.game_date)
        if self.game_id and any(v is not None for v in custom):
            raise ValueError("Usa game_id o bien opponent_team_id, is_home y game_date, no ambos.")
        if not self.game_id and any(v is None for v in custom):
            raise ValueError("Indica game_id o bien opponent_team_id, is_home y game_date.")
        return self

    def game_kwargs(self) -> dict:
        return {"game_id": self.game_id, "opponent_team_id": self.opponent_team_id, "is_home": self.is_home,
                "game_date": self.game_date}


class PlayerRequest(PlayerGameFields):
    lines: dict[Stat, float] | None = Field(
        None, description="Líneas personalizadas por estadística; por defecto, la proyección redondeada a X.5",
        examples=[{"PTS": 25.5, "PRA": 40}])

    @model_validator(mode="after")
    def _lines_range(self):
        for k, v in (self.lines or {}).items():
            if not 0 <= v <= 150:
                raise ValueError(f"Línea fuera de rango para {k}: {v}")
        return self


class PRARequest(PlayerGameFields):
    line: float | None = Field(None, ge=0, le=150, description="Por defecto, la proyección redondeada a X.5")


class ProbabilityRequest(BaseModel):
    """
    Probabilidad de superar una línea. Dos modos:
      - con player_id y partido: usa la proyección del modelo (PTS, REB, AST o PRA);
      - con mean: usa la distribución calibrada del proyecto para esa media (solo PTS, REB o AST).
    """
    stat: Stat
    line: float = LINE
    player_id: int | None = None
    game_id: str | None = None
    opponent_team_id: int | None = None
    is_home: bool | None = None
    game_date: date | None = None
    mean: float | None = Field(None, gt=0, le=80, description="Media proyectada (sin jugador)")
    include_distribution: bool = Field(False, description="Incluir P(valor) para dibujar el histograma")

    @model_validator(mode="after")
    def _mode(self):
        if (self.player_id is None) == (self.mean is None):
            raise ValueError("Indica player_id (con su partido) o mean, uno de los dos.")
        if self.player_id is not None:
            PlayerGameFields(player_id=self.player_id, game_id=self.game_id,
                             opponent_team_id=self.opponent_team_id, is_home=self.is_home, game_date=self.game_date)
        elif self.stat == "PRA":
            raise ValueError("Para PRA indica player_id: su distribución depende de PTS, REB y AST juntos.")
        return self


# --------------------------------------------------------------------------------------------- salidas
class PredictionMeta(BaseModel):
    generated_at: datetime
    data_as_of: date
    season: str
    disclaimer: str


class GamePredictionOut(BaseModel):
    game_id: str | None = Field(description="None si es un cruce hipotético")
    game_date: date
    season: str
    home_team_id: int
    away_team_id: int
    home_abbr: str
    away_abbr: str
    p_home_win: float
    p_away_win: float
    favorite: str
    confidence: Literal["alta", "media"]
    confidence_hist_accuracy: float = Field(description="Acierto histórico del favorito con ese nivel (test)")
    margin_pred: float
    total_pred: float
    home_pts_pred: float
    away_pts_pred: float
    home_days_rest: int
    away_days_rest: int
    meta: PredictionMeta


class LineProbability(BaseModel):
    line: float
    p_over: float
    p_under: float
    p_push: float = Field(description="Solo > 0 con líneas enteras")


class StatProjection(LineProbability):
    mean: float
    q10: float
    q50: float
    q90: float
    context: dict[str, float | None] = Field(
        description="Promedios previos al partido: l5 y l10 (últimos 5 y 10 partidos), season (promedio simple de "
                    "la temporada), vs_opp (carrera contra ese rival) y same_venue (carrera como local o visitante)")


class PlayerPredictionOut(BaseModel):
    player_id: int
    player_name: str
    team_id: int
    team_abbr: str | None
    opponent_abbr: str | None
    is_home: bool
    game_id: str | None
    game_date: date
    prior_games: int
    minutes_context: dict[str, float | None]
    vs_opp_games: int
    projections: dict[Stat, StatProjection]
    warnings: list[str]
    meta: PredictionMeta


class PRAPredictionOut(BaseModel):
    player_id: int
    player_name: str
    team_abbr: str | None
    opponent_abbr: str | None
    is_home: bool
    game_date: date
    pra: StatProjection
    components: dict[Literal["PTS", "REB", "AST"], float] = Field(description="Medias de PTS, REB y AST")
    warnings: list[str]
    meta: PredictionMeta


class DistributionPoint(BaseModel):
    value: int
    prob: float


class PlayerRef(BaseModel):
    player_id: int
    player_name: str
    game_date: date


class ProbabilityOut(LineProbability):
    stat: Stat
    mean: float
    player: PlayerRef | None = None
    distribution: list[DistributionPoint] | None = None
    warnings: list[str]
    note: str = ("No multiplicar probabilidades de varias selecciones: están correlacionadas "
                 "(mismo jugador o mismo partido).")
    meta: PredictionMeta
