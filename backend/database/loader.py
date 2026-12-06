"""
Carga de Parquet/JSON locales a PostgreSQL (idempotente: cada tabla se actualiza con UPSERT por su llave).

Orden: equipos -> jugadores -> partidos (jugados + calendario) -> estadísticas -> modelos y métricas ->
predicciones -> evaluación "live" (predicciones guardadas contra resultados reales).

Uso (Windows y Ubuntu, desde la raíz con el .venv activo):
    python -m backend.database.loader --create          # primera vez: crea tablas y carga todo
    python -m backend.database.loader                   # diario: estadísticas solo de los últimos días
    python -m backend.database.loader --full            # recarga completa de estadísticas
    python -m backend.database.loader --only predictions,evaluations
    python -m backend.database.loader --reset           # borra y recrea TODAS las tablas (cambio de esquema)
"""
from __future__ import annotations

import argparse
import glob
import json
import logging
import math
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import Engine, func, inspect, select
from sqlalchemy.orm import Session

from backend.database.models import (BOX_COLUMNS, Base, Evaluation, Game, GamePrediction, ModelRegistry, Player,
                                     PlayerGameStats, PlayerPrediction, PredictionRun, Team, TeamGameStats,
                                     normalize_name)
from backend.database.session import make_engine, safe_url, session_scope

log = logging.getLogger("db.loader")

DATA = Path("data")
SAVED = Path("models/saved")
STATS = ["PTS", "REB", "AST", "PRA"]
EXCLUDED_SEASON_TYPES = {"Pre Season", "All Star"}
INCREMENTAL_DAYS = 7
STEPS = ["teams", "players", "games", "team_stats", "player_stats", "models", "predictions", "evaluations"]


# --------------------------------------------------------------------------------------------- utilidades
def records(df: pd.DataFrame) -> list[dict]:
    """DataFrame -> lista de dicts con tipos nativos de Python y None en lugar de NaN/NaT."""
    cols = {}
    for c in df.columns:
        s = df[c]
        vals = s.tolist()
        if s.isna().any():
            mask = s.isna().tolist()
            vals = [None if m else v for v, m in zip(vals, mask)]
        cols[c] = vals
    n = len(df)
    return [{c: cols[c][i] for c in cols} for i in range(n)]


def upsert(session: Session, model, rows: list[dict] | pd.DataFrame, keys: list[str],
           update: bool = True, batch: int = 5000) -> int:
    """INSERT ... ON CONFLICT (keys) DO UPDATE/NOTHING. Funciona en PostgreSQL y SQLite (pruebas)."""
    if isinstance(rows, pd.DataFrame):
        rows = records(rows)
    if not rows:
        return 0
    dialect = session.get_bind().dialect.name
    if dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    elif dialect == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    else:
        raise RuntimeError(f"Dialecto no soportado: {dialect}")
    table = model.__table__
    cols = [c for c in rows[0] if c in table.c]
    stmt = insert(table)
    to_set = {c: stmt.excluded[c] for c in cols if c not in keys}
    if update and to_set:
        stmt = stmt.on_conflict_do_update(index_elements=keys, set_=to_set)
    else:
        stmt = stmt.on_conflict_do_nothing(index_elements=keys)
    for i in range(0, len(rows), batch):
        session.execute(stmt, rows[i:i + batch])
    return len(rows)


def _ts(value: str) -> datetime:
    t = pd.Timestamp(value)
    return (t if t.tzinfo else t.tz_localize("UTC")).to_pydatetime()


def _since(session: Session, model, full: bool) -> date | None:
    """Fecha desde la que se recargan estadísticas (None = todo)."""
    if full:
        return None
    last = session.execute(select(func.max(Game.game_date)).select_from(Game)
                           .join(model, model.game_id == Game.game_id)).scalar()
    return None if last is None else last - timedelta(days=INCREMENTAL_DAYS)


# --------------------------------------------------------------------------------------------- dimensiones
def load_teams(session: Session, teams: pd.DataFrame) -> int:
    df = teams.rename(columns={"id": "team_id"})[
        ["team_id", "abbreviation", "full_name", "nickname", "city", "state", "year_founded"]]
    return upsert(session, Team, df, ["team_id"])


def load_players(session: Session, player_games: pd.DataFrame, static: pd.DataFrame | None = None,
                 extra: pd.DataFrame | None = None) -> int:
    """Solo jugadores que aparecen en las estadísticas o en predicciones (no los 5000 históricos)."""
    cols = ["PLAYER_ID", "PLAYER_NAME", "GAME_DATE"]
    seen = player_games[cols]
    if extra is not None and len(extra):
        seen = pd.concat([seen, extra[cols]], ignore_index=True)
    last = seen.sort_values("GAME_DATE").drop_duplicates("PLAYER_ID", keep="last")
    df = pd.DataFrame({"player_id": last["PLAYER_ID"].astype("int64"), "full_name": last["PLAYER_NAME"],
                       "search_name": last["PLAYER_NAME"].map(normalize_name)})
    if static is not None and len(static):
        st = static.rename(columns={"id": "player_id"})[["player_id", "first_name", "last_name", "is_active"]]
        df = df.merge(st, on="player_id", how="left")
    else:
        df["first_name"] = df["last_name"] = df["is_active"] = None
    return upsert(session, Player, df, ["player_id"])


def build_games(games: pd.DataFrame, schedule: pd.DataFrame | None, team_ids: set[int]) -> pd.DataFrame:
    """Partidos jugados (fuente de verdad del resultado) + calendario (futuros, sede, hora, sede neutral)."""
    played = pd.DataFrame({
        "game_id": games["GAME_ID"], "game_date": pd.to_datetime(games["GAME_DATE"]).dt.date,
        "season": games["SEASON"], "season_type": games["SEASON_TYPE"], "status": "final",
        "home_team_id": games["HOME_TEAM_ID"], "away_team_id": games["AWAY_TEAM_ID"],
        "home_pts": games["HOME_PTS"], "away_pts": games["AWAY_PTS"],
    })
    if schedule is None or schedule.empty:
        out = played.assign(game_time_utc=None, arena=None, is_neutral=False)
    else:
        sc = schedule[~schedule["SEASON_TYPE"].isin(EXCLUDED_SEASON_TYPES)
                      & schedule["HOME_TEAM_ID"].isin(team_ids) & schedule["AWAY_TEAM_ID"].isin(team_ids)]
        extra = pd.DataFrame({
            "game_id": sc["GAME_ID"], "game_time_utc": sc["GAME_TIME_UTC"], "arena": sc["ARENA"],
            "is_neutral": sc["IS_NEUTRAL"].astype(bool),
        })
        out = played.merge(extra, on="game_id", how="left")
        out["is_neutral"] = out["is_neutral"].fillna(False).astype(bool)
        future = sc[~sc["GAME_ID"].isin(played["game_id"])]
        final = future["STATUS"].eq("final")
        fut = pd.DataFrame({
            "game_id": future["GAME_ID"], "game_date": pd.to_datetime(future["GAME_DATE"]).dt.date,
            "season": future["SEASON"], "season_type": future["SEASON_TYPE"], "status": future["STATUS"],
            "home_team_id": future["HOME_TEAM_ID"], "away_team_id": future["AWAY_TEAM_ID"],
            # marcador solo si terminó (en curso o programado = sin marcador)
            "home_pts": future["HOME_PTS"].where(final).astype("Int64"),
            "away_pts": future["AWAY_PTS"].where(final).astype("Int64"),
            "game_time_utc": future["GAME_TIME_UTC"], "arena": future["ARENA"],
            "is_neutral": future["IS_NEUTRAL"].astype(bool),
        })
        out = pd.concat([out, fut], ignore_index=True)
    out["game_time_utc"] = pd.to_datetime(out["game_time_utc"], utc=True)
    return out


def load_games(session: Session, games: pd.DataFrame, schedule: pd.DataFrame | None) -> int:
    team_ids = set(session.execute(select(Team.team_id)).scalars())
    return upsert(session, Game, build_games(games, schedule, team_ids), ["game_id"])


# --------------------------------------------------------------------------------------------- estadísticas
def _box(df: pd.DataFrame) -> pd.DataFrame:
    return df[[c.upper() for c in BOX_COLUMNS]].rename(columns=str.lower)


def _filter_since(df: pd.DataFrame, since: date | None) -> pd.DataFrame:
    if since is None:
        return df
    return df[pd.to_datetime(df["GAME_DATE"]).dt.date >= since]


def _known_games(session: Session) -> set[str]:
    return set(session.execute(select(Game.game_id)).scalars())


def load_team_stats(session: Session, team_games: pd.DataFrame, full: bool = False) -> int:
    tg = _filter_since(team_games, _since(session, TeamGameStats, full))
    tg = tg[tg["GAME_ID"].isin(_known_games(session))]
    df = pd.concat([pd.DataFrame({
        "game_id": tg["GAME_ID"], "team_id": tg["TEAM_ID"], "is_home": tg["IS_HOME"].astype(bool),
        "win": tg["WIN"].astype(bool), "minutes": tg["MIN"], "days_since_last": tg["DAYS_SINCE_LAST"],
        "b2b": tg["B2B"].astype(bool),
    }), _box(tg)], axis=1)
    return upsert(session, TeamGameStats, df, ["game_id", "team_id"])


def load_player_stats(session: Session, player_games: pd.DataFrame, full: bool = False) -> int:
    pg = _filter_since(player_games, _since(session, PlayerGameStats, full))
    pg = pg[pg["GAME_ID"].isin(_known_games(session))]
    df = pd.concat([pd.DataFrame({
        "game_id": pg["GAME_ID"], "player_id": pg["PLAYER_ID"], "team_id": pg["TEAM_ID"],
        "minutes": pg["MIN"], "is_outlier": pg["IS_OUTLIER"].astype(bool),
    }), _box(pg)], axis=1)
    return upsert(session, PlayerGameStats, df, ["game_id", "player_id"], batch=10000)


# --------------------------------------------------------------------------------------------- modelos
def _metric_rows(metrics: dict, model_id: int, now: datetime) -> list[dict]:
    """
    Aplana las métricas escalares del JSON de entrenamiento. La llave de primer nivel define el split
    ('validation' o 'test'); las listas (tablas de calibración) y bloques sin split (alphas, dispersión) se omiten:
    siguen completos en model_registry.metrics.
    """
    rows = []

    def walk(node, path):
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, path + [str(k)])
        elif isinstance(node, (int, float)) and not isinstance(node, bool) and math.isfinite(node):
            rows.append((path, float(node)))

    for top, node in metrics.items():
        if "validation" in top or top.endswith("_val"):
            split = "validation"
        elif "test" in top:
            split = "test"
        else:
            continue
        prefix = (top.replace("selection_validation", "selection").replace("validation", "")
                  .replace("test", "").strip("_"))
        before = len(rows)
        walk(node, [])
        for i in range(before, len(rows)):
            path, value = rows[i]
            target = path[0] if len(path) > 1 else "_all"
            rest = path[1:] if len(path) > 1 else path
            metric = ".".join(([prefix] if prefix else []) + rest)
            rows[i] = {"model_id": model_id, "split": split, "target": target[:40], "metric": metric[:80],
                       "value": value, "n": None, "computed_at": now}
    return rows


def _model_id(session: Session, name: str, trained_at: datetime, create: bool = True, **fields) -> int | None:
    row = session.execute(select(ModelRegistry).where(ModelRegistry.name == name,
                                                      ModelRegistry.trained_at == trained_at)).scalar()
    if row is None:
        if not create:
            return None
        row = ModelRegistry(name=name, trained_at=trained_at, **fields)
        session.add(row)
    else:
        for k, v in fields.items():
            setattr(row, k, v)
    session.flush()
    return row.model_id


def register_models(session: Session, saved: Path = SAVED) -> dict[str, int]:
    """Registra los modelos guardados en disco (los marca como activos) y sus métricas de val/test."""
    import joblib

    specs = {"games": ("game_model.joblib", "metrics_games.json"),
             "players": ("player_models.joblib", "metrics_players.json")}
    now = datetime.now(timezone.utc)
    ids = {}
    for name, (artifact, metrics_file) in specs.items():
        mpath, apath = saved / metrics_file, saved / artifact
        if not mpath.exists():
            log.warning("No existe %s: se omite el modelo %s", mpath, name)
            continue
        metrics = json.loads(mpath.read_text(encoding="utf-8"))
        meta = joblib.load(apath).get("meta", {}) if apath.exists() else {}
        trained_at = _ts(metrics["trained_at"])
        session.execute(ModelRegistry.__table__.update().where(ModelRegistry.name == name).values(is_active=False))
        mid = _model_id(session, name, trained_at, sklearn_version=metrics.get("sklearn"),
                        algorithms=metrics.get("selected"), seasons_trained=meta.get("seasons_trained"),
                        artifact_path=str(apath.as_posix()), metrics=metrics, is_active=True)
        upsert(session, Evaluation, _metric_rows(metrics, mid, now), ["model_id", "split", "target", "metric"])
        ids[name] = mid
    return ids


# --------------------------------------------------------------------------------------------- predicciones
def prediction_dirs(root: Path = DATA / "predictions") -> list[Path]:
    """Carpetas con fecha (latest/ es copia de la última y se omite)."""
    return sorted(Path(p).parent for p in glob.glob(str(root / "*" / "meta.json"))
                  if Path(p).parent.name != "latest")


def load_prediction_run(session: Session, meta: dict, games: pd.DataFrame, players: pd.DataFrame) -> int:
    known = _known_games(session)
    missing = sorted(set(games["GAME_ID"]) - known)
    if missing:
        log.warning("%d partidos predichos no están en games (¿falta cargar el calendario?): se omiten",
                    len(missing))
    models = meta.get("models", {})
    gid = _model_id(session, "games", _ts(models["games_trained_at"]),
                    sklearn_version=models.get("sklearn")) if models.get("games_trained_at") else None
    pid = _model_id(session, "players", _ts(models["players_trained_at"]),
                    sklearn_version=models.get("sklearn")) if models.get("players_trained_at") else None
    window = meta.get("window") or {}
    run = {
        "generated_at": _ts(meta["generated_at"]), "season": meta["season"],
        "data_as_of": pd.Timestamp(meta["data_as_of"]).date(),
        "window_start": pd.Timestamp(window["start"]).date() if window.get("start") else None,
        "window_days": window.get("days"), "game_model_id": gid, "player_model_id": pid,
        "disclaimer": meta["disclaimer"], "meta": meta,
    }
    upsert(session, PredictionRun, [run], ["generated_at"])
    run_id = session.execute(select(PredictionRun.run_id)
                             .where(PredictionRun.generated_at == run["generated_at"])).scalar_one()

    g = games[games["GAME_ID"].isin(known)]
    gdf = pd.DataFrame({
        "run_id": run_id, "game_id": g["GAME_ID"], "p_home_win": g["P_HOME_WIN"], "confidence": g["CONFIDENCE"],
        "confidence_hist_accuracy": g["CONFIDENCE_HIST_ACCURACY"], "margin_pred": g["MARGIN_PRED"],
        "total_pred": g["TOTAL_PRED"], "home_days_rest": g.get("HOME_DAYS_REST"),
        "away_days_rest": g.get("AWAY_DAYS_REST"),
    })
    upsert(session, GamePrediction, gdf, ["run_id", "game_id"])

    p = players[players["GAME_ID"].isin(known)]
    if len(p):
        new = p[~p["PLAYER_ID"].isin(set(session.execute(select(Player.player_id)).scalars()))]
        if len(new):  # jugadores sin estadísticas cargadas (raro): se crean con su nombre
            upsert(session, Player, pd.DataFrame({"player_id": new["PLAYER_ID"], "full_name": new["PLAYER_NAME"],
                                                  "search_name": new["PLAYER_NAME"].map(normalize_name)})
                   .drop_duplicates("player_id"), ["player_id"], update=False)
    long = []
    for stat in STATS:
        long.append(pd.DataFrame({
            "run_id": run_id, "game_id": p["GAME_ID"], "player_id": p["PLAYER_ID"], "stat": stat,
            "team_id": p["TEAM_ID"], "pred": p[f"{stat}_PRED"], "q10": p[f"{stat}_Q10"], "q50": p[f"{stat}_Q50"],
            "q90": p[f"{stat}_Q90"], "line": p[f"{stat}_LINE"], "p_over": p[f"{stat}_P_OVER"],
            "p_under": p[f"{stat}_P_UNDER"],
        }))
    upsert(session, PlayerPrediction, pd.concat(long, ignore_index=True),
           ["run_id", "game_id", "player_id", "stat"])
    return run_id


def load_predictions(session: Session, root: Path = DATA / "predictions") -> int:
    n = 0
    for d in prediction_dirs(root):
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        games = pd.read_parquet(d / "games.parquet")
        players = pd.read_parquet(d / "players.parquet") if (d / "players.parquet").exists() else pd.DataFrame()
        load_prediction_run(session, meta, games, players)
        n += 1
    return n


# --------------------------------------------------------------------------------------------- evaluación live
def _latest_before_game(df: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Para cada predicción, la última corrida cuyos datos terminan antes del día del partido (sin fuga)."""
    df = df[pd.to_datetime(df["data_as_of"]) < pd.to_datetime(df["game_date"])]
    return df.sort_values("generated_at").drop_duplicates(keys, keep="last")


def evaluate_live(session: Session) -> int:
    """
    Compara predicciones guardadas con resultados reales (partidos 'final'). Se recalcula completa en cada carga.
    Partidos: accuracy, Brier y log loss de la probabilidad local. Jugadores (solo quienes jugaron): MAE,
    cobertura del intervalo [q10, q90], Brier de P(superar la línea) y la tasa de jugadores predichos que no
    jugaron (bajas no modeladas).
    """
    conn = session.connection()
    now = datetime.now(timezone.utc)
    rows = []

    gq = (select(GamePrediction.game_id, GamePrediction.p_home_win, PredictionRun.generated_at,
                 PredictionRun.data_as_of, PredictionRun.game_model_id.label("model_id"), Game.game_date,
                 Game.home_pts, Game.away_pts)
          .join(PredictionRun, PredictionRun.run_id == GamePrediction.run_id)
          .join(Game, Game.game_id == GamePrediction.game_id)
          .where(Game.status == "final", Game.home_pts.is_not(None)))
    g = _latest_before_game(pd.read_sql(gq, conn), ["game_id"])
    g = g[g["model_id"].notna()]
    for mid, d in g.groupby("model_id"):
        y = (d["home_pts"] > d["away_pts"]).astype(float).to_numpy()
        p = d["p_home_win"].clip(1e-6, 1 - 1e-6).to_numpy()
        vals = {"accuracy": float(((p >= 0.5) == (y == 1)).mean()), "brier": float(np.mean((p - y) ** 2)),
                "log_loss": float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))}
        rows += [{"model_id": int(mid), "split": "live", "target": "win", "metric": k, "value": v,
                  "n": len(d), "computed_at": now} for k, v in vals.items()]

    pq = (select(PlayerPrediction.game_id, PlayerPrediction.player_id, PlayerPrediction.stat, PlayerPrediction.pred,
                 PlayerPrediction.q10, PlayerPrediction.q90, PlayerPrediction.line, PlayerPrediction.p_over,
                 PredictionRun.generated_at, PredictionRun.data_as_of,
                 PredictionRun.player_model_id.label("model_id"), Game.game_date)
          .join(PredictionRun, PredictionRun.run_id == PlayerPrediction.run_id)
          .join(Game, Game.game_id == PlayerPrediction.game_id)
          .where(Game.status == "final"))
    p = _latest_before_game(pd.read_sql(pq, conn), ["game_id", "player_id", "stat"])
    p = p[p["model_id"].notna()]
    if len(p):
        played_games = set(session.execute(select(PlayerGameStats.game_id).distinct()).scalars())
        p = p[p["game_id"].isin(played_games)]  # solo partidos con estadísticas ya cargadas
        box = pd.read_sql(select(PlayerGameStats.game_id, PlayerGameStats.player_id, PlayerGameStats.pts,
                                 PlayerGameStats.reb, PlayerGameStats.ast, PlayerGameStats.pra)
                          .where(PlayerGameStats.game_id.in_(sorted(set(p["game_id"])) or [""])), conn)
        box = box.melt(["game_id", "player_id"], var_name="stat", value_name="actual")
        box["stat"] = box["stat"].str.upper()
        p = p.merge(box, on=["game_id", "player_id", "stat"], how="left")
    for (mid, stat), d in p.groupby(["model_id", "stat"]):
        n_all = len(d)
        d = d[d["actual"].notna()]
        vals = {"did_not_play_rate": (n_all - len(d)) / n_all if n_all else float("nan")}
        if len(d):
            y = d["actual"].to_numpy(float)
            over = (y > d["line"].to_numpy()).astype(float)
            vals.update({"mae": float(np.mean(np.abs(y - d["pred"]))),
                         "coverage_80": float(np.mean((y >= d["q10"]) & (y <= d["q90"]))),
                         "brier_line": float(np.mean((d["p_over"].to_numpy() - over) ** 2))})
        rows += [{"model_id": int(mid), "split": "live", "target": stat, "metric": k, "value": float(v),
                  "n": len(d) if k != "did_not_play_rate" else n_all, "computed_at": now}
                 for k, v in vals.items() if not math.isnan(v)]
    upsert(session, Evaluation, rows, ["model_id", "split", "target", "metric"])
    return len(rows)


# --------------------------------------------------------------------------------------------- orquestación
def create_schema(engine: Engine) -> None:
    Base.metadata.create_all(engine)


def run(engine: Engine, steps: list[str] | None = None, full: bool = False, data: Path = DATA,
        saved: Path = SAVED) -> dict[str, int]:
    steps = steps or STEPS
    proc = data / "processed"
    result = {}

    def read(path, **kw):
        return pd.read_parquet(path, **kw) if Path(path).exists() else None

    player_games = None
    for step in steps:
        t0 = time.time()
        with session_scope(engine) as s:
            if step == "teams":
                n = load_teams(s, read(proc / "teams.parquet"))
            elif step == "players":
                player_games = player_games if player_games is not None else read(proc / "player_games.parquet")
                n = load_players(s, player_games, read(data / "raw/static/players.parquet"))
            elif step == "games":
                files = sorted(glob.glob(str(data / "raw/schedule/schedule_*.parquet")))
                schedule = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True) if files else None
                n = load_games(s, read(proc / "games.parquet"), schedule)
            elif step == "team_stats":
                n = load_team_stats(s, read(proc / "team_games.parquet"), full)
            elif step == "player_stats":
                player_games = player_games if player_games is not None else read(proc / "player_games.parquet")
                n = load_player_stats(s, player_games, full)
            elif step == "models":
                n = len(register_models(s, saved))
            elif step == "predictions":
                n = load_predictions(s, data / "predictions")
            elif step == "evaluations":
                n = evaluate_live(s)
            else:
                raise ValueError(f"Paso desconocido: {step}. Opciones: {', '.join(STEPS)}")
        result[step] = n
        log.info("%-13s %8d filas  (%.1fs)", step, n, time.time() - t0)
    return result


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    ap = argparse.ArgumentParser(description="Carga los datos del proyecto a PostgreSQL.")
    ap.add_argument("--create", action="store_true", help="crear tablas si no existen")
    ap.add_argument("--reset", action="store_true",
                    help="BORRA y recrea todas las tablas (usar tras cambiar el esquema; implica --full)")
    ap.add_argument("--full", action="store_true", help="recargar todas las estadísticas, no solo los últimos días")
    ap.add_argument("--only", help=f"pasos separados por coma ({','.join(STEPS)})")
    args = ap.parse_args()

    engine = make_engine()
    log.info("Base de datos: %s", safe_url())
    if args.reset:
        log.warning("--reset: borrando todas las tablas de %s", safe_url())
        Base.metadata.drop_all(engine)
        args.create = args.full = True
    if args.create:
        create_schema(engine)
    missing = [t for t in Base.metadata.tables if not inspect(engine).has_table(t)]
    if missing:
        raise SystemExit(f"Faltan tablas ({', '.join(missing)}). Ejecuta con --create.")
    steps = [s.strip() for s in args.only.split(",")] if args.only else None
    run(engine, steps, full=args.full)
    log.info("Listo.")


if __name__ == "__main__":
    main()
