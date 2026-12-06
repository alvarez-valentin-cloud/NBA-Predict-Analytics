"""Esquemas de respuesta de los endpoints de consulta (GET)."""
from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class TeamOut(Out):
    team_id: int
    abbreviation: str
    full_name: str
    nickname: str
    city: str | None = None
    state: str | None = None
    year_founded: int | None = None


class PlayerOut(Out):
    player_id: int
    full_name: str
    is_active: bool | None = None
    team_id: int = Field(description="Equipo de su partido más reciente")
    abbreviation: str
    last_game_date: date
    games: int = Field(description="Partidos jugados (en la temporada pedida o en todo el historial)")


class PlayerGameOut(Out):
    game_id: str
    game_date: date
    season: str
    season_type: str
    is_home: bool
    opponent: str
    win: bool | None = None
    team_id: int
    minutes: float | None = None
    pts: int | None = None
    reb: int | None = None
    ast: int | None = None
    pra: int | None = None
    fgm: int | None = None
    fga: int | None = None
    fg_pct: float | None = None
    fg3m: int | None = None
    fg3a: int | None = None
    fg3_pct: float | None = None
    ftm: int | None = None
    fta: int | None = None
    ft_pct: float | None = None
    oreb: int | None = None
    dreb: int | None = None
    stl: int | None = None
    blk: int | None = None
    tov: int | None = None
    pf: int | None = None
    plus_minus: int | None = None
    is_outlier: bool = False


class Averages(BaseModel):
    games: int
    minutes: float | None = None
    pts: float | None = None
    reb: float | None = None
    ast: float | None = None
    pra: float | None = None


class PlayerStatsOut(BaseModel):
    player_id: int
    full_name: str
    season: str | None = Field(None, description="Temporada mostrada (por defecto la más reciente del jugador)")
    averages: dict[str, Averages] = Field(description="Promedios: last5, last10 y season")
    games: list[PlayerGameOut]


class GameOut(Out):
    game_id: str
    game_date: date
    game_time_utc: datetime | None = None
    season: str
    status: str
    arena: str | None = None
    is_neutral: bool = False
    home_team_id: int
    home_abbr: str
    away_team_id: int
    away_abbr: str
    # predicción más reciente (None si el partido aún no tiene)
    run_id: int | None = None
    generated_at: datetime | None = None
    data_as_of: date | None = None
    p_home_win: float | None = None
    p_away_win: float | None = None
    favorite: str | None = None
    confidence: str | None = None
    confidence_hist_accuracy: float | None = Field(None, description="Acierto del favorito en test con ese nivel")
    margin_pred: float | None = None
    total_pred: float | None = None
    home_pts_pred: float | None = None
    away_pts_pred: float | None = None
    home_days_rest: int | None = None
    away_days_rest: int | None = None


class GamesResponse(BaseModel):
    start: date
    days: int
    games: list[GameOut]
    disclaimer: str


class PlayerPredictionOut(Out):
    game_id: str
    game_date: date
    player_id: int
    full_name: str
    team: str
    stat: str
    pred: float
    q10: float
    q50: float
    q90: float
    line: float
    p_over: float
    p_under: float
    generated_at: datetime
    run_id: int


class PlayerPredictionsResponse(BaseModel):
    predictions: list[PlayerPredictionOut]
    disclaimer: str


class HistoryGameOut(GameOut):
    home_pts: int
    away_pts: int
    correct: bool


class HistorySummary(BaseModel):
    n_games: int
    accuracy: float | None = None
    brier: float | None = None


class HistoryResponse(BaseModel):
    summary: HistorySummary
    games: list[HistoryGameOut]


class ModelOut(Out):
    model_id: int
    name: str
    trained_at: datetime
    sklearn_version: str | None = None
    algorithms: dict | None = None
    seasons_trained: list | None = None
    artifact_path: str | None = None
    is_active: bool


class MetricOut(Out):
    split: str
    target: str
    metric: str
    value: float
    n: int | None = None
    computed_at: datetime


class ModelMetricsResponse(BaseModel):
    model: ModelOut
    metrics: list[MetricOut]


class HealthOut(BaseModel):
    status: str
    database: bool
    predictor: bool
    data_as_of: date | None = None
    season: str | None = None
    models_loaded_at: datetime | None = Field(None, description="Última carga (o recarga) de modelos y datos, UTC")
    detail: str | None = None
