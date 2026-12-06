"""
Consultas de lectura que usará la API (Fase 6). Devuelven listas de dicts (filas) listas para Pydantic.

Lo derivable se calcula aquí y no se guarda: P(visitante) = 1 - P(local), favorito, marcadores proyectados
((total ± margen) / 2), rival, local/visitante del jugador y acierto de las predicciones pasadas.
"""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import Select, and_, case, func, literal, or_, select
from sqlalchemy.orm import Session, aliased

from backend.database.models import (Evaluation, Game, GamePrediction, ModelRegistry, Player, PlayerGameStats,
                                     PlayerPrediction, PredictionRun, Team, TeamGameStats, normalize_name)

Home, Away = aliased(Team, name="home"), aliased(Team, name="away")


def _rows(session: Session, stmt: Select) -> list[dict]:
    return [dict(r) for r in session.execute(stmt).mappings()]


# --------------------------------------------------------------------------------------------- catálogos
def list_teams(session: Session) -> list[dict]:
    return _rows(session, select(*Team.__table__.c).order_by(Team.abbreviation))


def search_players(session: Session, name: str | None = None, season: str | None = None,
                   limit: int = 50) -> list[dict]:
    """Jugadores con su equipo más reciente y partidos jugados (opcionalmente en una temporada)."""
    last = (select(PlayerGameStats.player_id, PlayerGameStats.team_id, Game.game_date,
                   func.row_number().over(partition_by=PlayerGameStats.player_id,
                                          order_by=Game.game_date.desc()).label("rn"))
            .join(Game, Game.game_id == PlayerGameStats.game_id))
    games_count = select(PlayerGameStats.player_id, func.count().label("games")).join(
        Game, Game.game_id == PlayerGameStats.game_id)
    if season:
        last = last.where(Game.season == season)
        games_count = games_count.where(Game.season == season)
    last = last.subquery()
    games_count = games_count.group_by(PlayerGameStats.player_id).subquery()
    stmt = (select(Player.player_id, Player.full_name, Player.is_active, Team.team_id, Team.abbreviation,
                   last.c.game_date.label("last_game_date"), games_count.c.games)
            .join(last, and_(last.c.player_id == Player.player_id, last.c.rn == 1))
            .join(Team, Team.team_id == last.c.team_id)
            .join(games_count, games_count.c.player_id == Player.player_id)
            .order_by(Player.full_name).limit(limit))
    if name:
        stmt = stmt.where(Player.search_name.contains(normalize_name(name), autoescape=True))
    return _rows(session, stmt)


def get_player(session: Session, player_id: int) -> dict | None:
    rows = _rows(session, select(*Player.__table__.c).where(Player.player_id == player_id))
    return rows[0] if rows else None


# --------------------------------------------------------------------------------------------- estadísticas
def player_game_log(session: Session, player_id: int, season: str | None = None,
                    last_n: int | None = None) -> list[dict]:
    """Partidos del jugador (más recientes primero) con rival y sede derivados de games."""
    is_home = PlayerGameStats.team_id == Game.home_team_id
    Opp = aliased(Team, name="opp")
    stmt = (select(Game.game_id, Game.game_date, Game.season, Game.season_type,
                   is_home.label("is_home"), Opp.abbreviation.label("opponent"),
                   case((is_home, Game.home_pts > Game.away_pts), else_=Game.away_pts > Game.home_pts).label("win"),
                   *[c for c in PlayerGameStats.__table__.c if c.name not in ("game_id", "player_id")])
            .join(Game, Game.game_id == PlayerGameStats.game_id)
            .join(Opp, Opp.team_id == case((is_home, Game.away_team_id), else_=Game.home_team_id))
            .where(PlayerGameStats.player_id == player_id)
            .order_by(Game.game_date.desc()))
    if season:
        stmt = stmt.where(Game.season == season)
    if last_n:
        stmt = stmt.limit(last_n)
    return _rows(session, stmt)


def team_game_log(session: Session, team_id: int, season: str | None = None,
                  last_n: int | None = None) -> list[dict]:
    Opp = aliased(TeamGameStats, name="opp_stats")
    OppTeam = aliased(Team, name="opp_team")
    stmt = (select(Game.game_id, Game.game_date, Game.season, Game.season_type, TeamGameStats.is_home,
                   OppTeam.abbreviation.label("opponent"), TeamGameStats.win,
                   *[c for c in TeamGameStats.__table__.c if c.name not in ("game_id", "team_id", "is_home", "win")],
                   Opp.pts.label("opp_pts"))
            .join(Game, Game.game_id == TeamGameStats.game_id)
            .join(Opp, and_(Opp.game_id == TeamGameStats.game_id, Opp.team_id != TeamGameStats.team_id))
            .join(OppTeam, OppTeam.team_id == Opp.team_id)
            .where(TeamGameStats.team_id == team_id)
            .order_by(Game.game_date.desc()))
    if season:
        stmt = stmt.where(Game.season == season)
    if last_n:
        stmt = stmt.limit(last_n)
    return _rows(session, stmt)


# --------------------------------------------------------------------------------------------- predicciones
def _latest_run_per_game():
    """Última corrida que predijo cada partido."""
    return (select(GamePrediction.game_id, func.max(PredictionRun.generated_at).label("generated_at"))
            .join(PredictionRun, PredictionRun.run_id == GamePrediction.run_id)
            .group_by(GamePrediction.game_id).subquery())


def _game_prediction_columns():
    p = GamePrediction.p_home_win
    return [
        GamePrediction.run_id, PredictionRun.generated_at, PredictionRun.data_as_of,
        p.label("p_home_win"), (literal(1.0) - p).label("p_away_win"),
        case((p.is_(None), None), (p >= 0.5, Home.abbreviation), else_=Away.abbreviation).label("favorite"),
        GamePrediction.confidence, GamePrediction.confidence_hist_accuracy, GamePrediction.margin_pred,
        GamePrediction.total_pred,
        ((GamePrediction.total_pred + GamePrediction.margin_pred) / 2).label("home_pts_pred"),
        ((GamePrediction.total_pred - GamePrediction.margin_pred) / 2).label("away_pts_pred"),
        GamePrediction.home_days_rest, GamePrediction.away_days_rest, PredictionRun.disclaimer,
    ]


def upcoming_games(session: Session, start: date, days: int = 3) -> list[dict]:
    """Partidos no terminados entre start y start + days - 1, con su predicción más reciente (si hay)."""
    latest = _latest_run_per_game()
    stmt = (select(Game.game_id, Game.game_date, Game.game_time_utc, Game.season, Game.status, Game.arena,
                   Game.is_neutral, Home.team_id.label("home_team_id"), Home.abbreviation.label("home_abbr"),
                   Away.team_id.label("away_team_id"), Away.abbreviation.label("away_abbr"),
                   *_game_prediction_columns())
            .join(Home, Home.team_id == Game.home_team_id)
            .join(Away, Away.team_id == Game.away_team_id)
            .outerjoin(latest, latest.c.game_id == Game.game_id)
            .outerjoin(PredictionRun, PredictionRun.generated_at == latest.c.generated_at)
            .outerjoin(GamePrediction, and_(GamePrediction.run_id == PredictionRun.run_id,
                                            GamePrediction.game_id == Game.game_id))
            .where(Game.game_date >= start, Game.game_date < start + timedelta(days=days),
                   Game.status != "final")
            .order_by(Game.game_date, Game.game_time_utc, Game.game_id))
    return _rows(session, stmt)


def latest_player_predictions(session: Session, game_id: str | None = None, player_id: int | None = None,
                              stat: str | None = None) -> list[dict]:
    """Predicciones de jugadores de la corrida más reciente para cada partido."""
    latest = _latest_run_per_game()
    stmt = (select(PlayerPrediction.game_id, Game.game_date, PlayerPrediction.player_id, Player.full_name,
                   Team.abbreviation.label("team"), PlayerPrediction.stat, PlayerPrediction.pred,
                   PlayerPrediction.q10, PlayerPrediction.q50, PlayerPrediction.q90, PlayerPrediction.line,
                   PlayerPrediction.p_over, PlayerPrediction.p_under, PredictionRun.generated_at,
                   PredictionRun.run_id)
            .join(PredictionRun, PredictionRun.run_id == PlayerPrediction.run_id)
            .join(latest, and_(latest.c.game_id == PlayerPrediction.game_id,
                               latest.c.generated_at == PredictionRun.generated_at))
            .join(Game, Game.game_id == PlayerPrediction.game_id)
            .join(Player, Player.player_id == PlayerPrediction.player_id)
            .join(Team, Team.team_id == PlayerPrediction.team_id)
            .order_by(Game.game_date, PlayerPrediction.game_id, Team.abbreviation, PlayerPrediction.pred.desc()))
    if game_id:
        stmt = stmt.where(PlayerPrediction.game_id == game_id)
    if player_id:
        stmt = stmt.where(PlayerPrediction.player_id == player_id)
    if stat:
        stmt = stmt.where(PlayerPrediction.stat == stat.upper())
    return _rows(session, stmt)


def prediction_history(session: Session, start: date | None = None, end: date | None = None,
                       team_id: int | None = None, limit: int = 200) -> list[dict]:
    """
    Predicciones de partidos ya jugados contra el resultado real (la última corrida hecha con datos anteriores
    al día del partido). correct = el favorito ganó.
    """
    ranked = (select(GamePrediction.run_id, GamePrediction.game_id,
                     func.row_number().over(partition_by=GamePrediction.game_id,
                                            order_by=PredictionRun.generated_at.desc()).label("rn"))
              .join(PredictionRun, PredictionRun.run_id == GamePrediction.run_id)
              .join(Game, Game.game_id == GamePrediction.game_id)
              .where(PredictionRun.data_as_of < Game.game_date, Game.status == "final")).subquery()
    home_won = Game.home_pts > Game.away_pts
    stmt = (select(Game.game_id, Game.game_date, Game.game_time_utc, Game.season, Game.status, Game.arena,
                   Game.is_neutral, Home.team_id.label("home_team_id"), Home.abbreviation.label("home_abbr"),
                   Away.team_id.label("away_team_id"), Away.abbreviation.label("away_abbr"),
                   Game.home_pts, Game.away_pts,
                   *_game_prediction_columns(),
                   ((GamePrediction.p_home_win >= 0.5) == home_won).label("correct"))
            .join(ranked, and_(ranked.c.game_id == Game.game_id, ranked.c.rn == 1))
            .join(GamePrediction, and_(GamePrediction.run_id == ranked.c.run_id,
                                       GamePrediction.game_id == Game.game_id))
            .join(PredictionRun, PredictionRun.run_id == GamePrediction.run_id)
            .join(Home, Home.team_id == Game.home_team_id)
            .join(Away, Away.team_id == Game.away_team_id)
            .order_by(Game.game_date.desc(), Game.game_id).limit(limit))
    if start:
        stmt = stmt.where(Game.game_date >= start)
    if end:
        stmt = stmt.where(Game.game_date <= end)
    if team_id:
        stmt = stmt.where(or_(Game.home_team_id == team_id, Game.away_team_id == team_id))
    return _rows(session, stmt)


# --------------------------------------------------------------------------------------------- modelos
def active_models(session: Session) -> list[dict]:
    cols = [c for c in ModelRegistry.__table__.c if c.name != "metrics"]
    return _rows(session, select(*cols).where(ModelRegistry.is_active.is_(True)).order_by(ModelRegistry.name))


def model_metrics(session: Session, name: str, split: str | None = None) -> list[dict]:
    """Métricas del modelo activo ('games' o 'players'): validation, test y live."""
    stmt = (select(Evaluation.split, Evaluation.target, Evaluation.metric, Evaluation.value, Evaluation.n,
                   Evaluation.computed_at)
            .join(ModelRegistry, ModelRegistry.model_id == Evaluation.model_id)
            .where(ModelRegistry.name == name, ModelRegistry.is_active.is_(True))
            .order_by(Evaluation.split, Evaluation.target, Evaluation.metric))
    if split:
        stmt = stmt.where(Evaluation.split == split)
    return _rows(session, stmt)


def active_model_metrics_json(session: Session, name: str) -> dict | None:
    """JSON completo de métricas del modelo activo (incluye tablas de calibración)."""
    return session.execute(select(ModelRegistry.metrics)
                           .where(ModelRegistry.name == name, ModelRegistry.is_active.is_(True))).scalar()
