"""
Esquema relacional (SQLAlchemy 2.x, estilo declarativo con tipos).

Principio: guardar una sola vez lo que se consulta; lo derivable se calcula al consultar.
  - Nada de nombres ni abreviaturas repetidos en las tablas de estadísticas (se obtienen por JOIN).
  - Las estadísticas del rival no se copian: están en la otra fila de team_game_stats del mismo partido.
  - Las predicciones se agrupan en corridas (prediction_runs): la fecha, la temporada, los modelos usados y la
    advertencia se guardan una vez por corrida, no en cada fila.
  - Las predicciones de jugadores van en formato largo (una fila por estadística): PTS, REB, AST y PRA.
Datos pesados (features, historial crudo) siguen en Parquet/S3; aquí va lo que la API y el dashboard consultan.
"""
from __future__ import annotations

import unicodedata
from datetime import date, datetime

from sqlalchemy import (JSON, BigInteger, Boolean, Computed, Date, DateTime, Float, ForeignKey, Index, Integer,
                        SmallInteger, String, Text, UniqueConstraint)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

JSONType = JSON().with_variant(JSONB(), "postgresql")


def normalize_name(name: str | None) -> str:
    """'Nikola Jokić' -> 'nikola jokic' (sin acentos, minúsculas, espacios simples)."""
    text = unicodedata.normalize("NFKD", name or "")
    return " ".join("".join(ch for ch in text if not unicodedata.combining(ch)).lower().split())


class Base(DeclarativeBase):
    pass


class Team(Base):
    __tablename__ = "teams"
    team_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    abbreviation: Mapped[str] = mapped_column(String(5), unique=True)
    full_name: Mapped[str] = mapped_column(String(60))
    nickname: Mapped[str] = mapped_column(String(40))
    city: Mapped[str | None] = mapped_column(String(40))
    state: Mapped[str | None] = mapped_column(String(40))
    year_founded: Mapped[int | None] = mapped_column(SmallInteger)


class Player(Base):
    __tablename__ = "players"
    player_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(80))
    # nombre en minúsculas y sin acentos para buscar "jokic" -> "Nikola Jokić" en cualquier base
    search_name: Mapped[str] = mapped_column(String(80), index=True)
    first_name: Mapped[str | None] = mapped_column(String(40))
    last_name: Mapped[str | None] = mapped_column(String(50))
    is_active: Mapped[bool | None] = mapped_column(Boolean)


class Game(Base):
    """Partidos jugados (de data/processed) y programados (del calendario). status: scheduled, live o final."""
    __tablename__ = "games"
    game_id: Mapped[str] = mapped_column(String(12), primary_key=True)
    game_date: Mapped[date] = mapped_column(Date, index=True)
    season: Mapped[str] = mapped_column(String(7), index=True)
    season_type: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(10))
    home_team_id: Mapped[int] = mapped_column(ForeignKey("teams.team_id"), index=True)
    away_team_id: Mapped[int] = mapped_column(ForeignKey("teams.team_id"), index=True)
    home_pts: Mapped[int | None] = mapped_column(SmallInteger)
    away_pts: Mapped[int | None] = mapped_column(SmallInteger)
    game_time_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    arena: Mapped[str | None] = mapped_column(String(80))
    is_neutral: Mapped[bool] = mapped_column(Boolean, default=False)

    home_team: Mapped[Team] = relationship(foreign_keys=[home_team_id])
    away_team: Mapped[Team] = relationship(foreign_keys=[away_team_id])


class BoxScore:
    """Estadísticas de caja comunes a equipos y jugadores (mixin: las columnas se copian a cada tabla)."""
    fgm: Mapped[int | None] = mapped_column(SmallInteger)
    fga: Mapped[int | None] = mapped_column(SmallInteger)
    fg_pct: Mapped[float | None] = mapped_column(Float)
    fg3m: Mapped[int | None] = mapped_column(SmallInteger)
    fg3a: Mapped[int | None] = mapped_column(SmallInteger)
    fg3_pct: Mapped[float | None] = mapped_column(Float)
    ftm: Mapped[int | None] = mapped_column(SmallInteger)
    fta: Mapped[int | None] = mapped_column(SmallInteger)
    ft_pct: Mapped[float | None] = mapped_column(Float)
    oreb: Mapped[int | None] = mapped_column(SmallInteger)
    dreb: Mapped[int | None] = mapped_column(SmallInteger)
    reb: Mapped[int | None] = mapped_column(SmallInteger)
    ast: Mapped[int | None] = mapped_column(SmallInteger)
    stl: Mapped[int | None] = mapped_column(SmallInteger)
    blk: Mapped[int | None] = mapped_column(SmallInteger)
    tov: Mapped[int | None] = mapped_column(SmallInteger)
    pf: Mapped[int | None] = mapped_column(SmallInteger)
    pts: Mapped[int | None] = mapped_column(SmallInteger)
    plus_minus: Mapped[int | None] = mapped_column(SmallInteger)


BOX_COLUMNS = ["fgm", "fga", "fg_pct", "fg3m", "fg3a", "fg3_pct", "ftm", "fta", "ft_pct", "oreb", "dreb", "reb",
               "ast", "stl", "blk", "tov", "pf", "pts", "plus_minus"]


class TeamGameStats(BoxScore, Base):
    """Una fila por equipo y partido. El rival sale de la otra fila del mismo game_id."""
    __tablename__ = "team_game_stats"
    game_id: Mapped[str] = mapped_column(ForeignKey("games.game_id", ondelete="CASCADE"), primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.team_id"), primary_key=True)
    is_home: Mapped[bool] = mapped_column(Boolean)
    win: Mapped[bool] = mapped_column(Boolean)
    minutes: Mapped[int] = mapped_column(SmallInteger)
    days_since_last: Mapped[int | None] = mapped_column(SmallInteger)
    b2b: Mapped[bool | None] = mapped_column(Boolean)

    __table_args__ = (Index("ix_team_game_stats_team", "team_id"),)


class PlayerGameStats(BoxScore, Base):
    """Una fila por jugador y partido. PRA es columna generada por la base (pts + reb + ast)."""
    __tablename__ = "player_game_stats"
    game_id: Mapped[str] = mapped_column(ForeignKey("games.game_id", ondelete="CASCADE"), primary_key=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.player_id"), primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.team_id"))
    minutes: Mapped[float | None] = mapped_column(Float)
    is_outlier: Mapped[bool] = mapped_column(Boolean, default=False)
    pra: Mapped[int | None] = mapped_column(SmallInteger, Computed("pts + reb + ast", persisted=True))

    __table_args__ = (Index("ix_player_game_stats_player", "player_id"),
                      Index("ix_player_game_stats_team", "team_id"))


class ModelRegistry(Base):
    """Un registro por modelo entrenado (name = 'games' o 'players'; versión = fecha de entrenamiento)."""
    __tablename__ = "model_registry"
    model_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(20))
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sklearn_version: Mapped[str | None] = mapped_column(String(20))
    algorithms: Mapped[dict | None] = mapped_column(JSONType)
    seasons_trained: Mapped[list | None] = mapped_column(JSONType)
    artifact_path: Mapped[str | None] = mapped_column(String(200))
    metrics: Mapped[dict | None] = mapped_column(JSONType)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (UniqueConstraint("name", "trained_at", name="uq_model_name_version"),)


class Evaluation(Base):
    """
    Métricas escalares por modelo. split: 'validation' y 'test' (del entrenamiento) o 'live' (predicciones
    guardadas contra resultados reales, se recalcula en cada carga).
    """
    __tablename__ = "evaluations"
    evaluation_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("model_registry.model_id", ondelete="CASCADE"))
    split: Mapped[str] = mapped_column(String(12))
    target: Mapped[str] = mapped_column(String(40))
    metric: Mapped[str] = mapped_column(String(80))
    value: Mapped[float] = mapped_column(Float)
    n: Mapped[int | None] = mapped_column(Integer)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (UniqueConstraint("model_id", "split", "target", "metric", name="uq_evaluation"),)


class PredictionRun(Base):
    """Una ejecución de models.inference (un meta.json)."""
    __tablename__ = "prediction_runs"
    run_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), unique=True)
    season: Mapped[str] = mapped_column(String(7))
    data_as_of: Mapped[date] = mapped_column(Date)
    window_start: Mapped[date | None] = mapped_column(Date)
    window_days: Mapped[int | None] = mapped_column(SmallInteger)
    game_model_id: Mapped[int | None] = mapped_column(ForeignKey("model_registry.model_id"))
    player_model_id: Mapped[int | None] = mapped_column(ForeignKey("model_registry.model_id"))
    disclaimer: Mapped[str] = mapped_column(Text)
    meta: Mapped[dict | None] = mapped_column(JSONType)


class GamePrediction(Base):
    __tablename__ = "game_predictions"
    run_id: Mapped[int] = mapped_column(ForeignKey("prediction_runs.run_id", ondelete="CASCADE"), primary_key=True)
    game_id: Mapped[str] = mapped_column(ForeignKey("games.game_id"), primary_key=True)
    p_home_win: Mapped[float] = mapped_column(Float)
    confidence: Mapped[str] = mapped_column(String(10))
    confidence_hist_accuracy: Mapped[float | None] = mapped_column(Float)
    margin_pred: Mapped[float] = mapped_column(Float)
    total_pred: Mapped[float] = mapped_column(Float)
    home_days_rest: Mapped[int | None] = mapped_column(SmallInteger)
    away_days_rest: Mapped[int | None] = mapped_column(SmallInteger)

    __table_args__ = (Index("ix_game_predictions_game", "game_id"),)


class PlayerPrediction(Base):
    __tablename__ = "player_predictions"
    run_id: Mapped[int] = mapped_column(ForeignKey("prediction_runs.run_id", ondelete="CASCADE"), primary_key=True)
    game_id: Mapped[str] = mapped_column(ForeignKey("games.game_id"), primary_key=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.player_id"), primary_key=True)
    stat: Mapped[str] = mapped_column(String(3), primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.team_id"))
    pred: Mapped[float] = mapped_column(Float)
    q10: Mapped[float] = mapped_column(Float)
    q50: Mapped[float] = mapped_column(Float)
    q90: Mapped[float] = mapped_column(Float)
    line: Mapped[float] = mapped_column(Float)
    p_over: Mapped[float] = mapped_column(Float)
    p_under: Mapped[float] = mapped_column(Float)

    __table_args__ = (Index("ix_player_predictions_player", "player_id"),
                      Index("ix_player_predictions_game", "game_id"))
