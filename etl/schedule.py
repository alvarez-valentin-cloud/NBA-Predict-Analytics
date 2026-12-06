"""
etl/schedule.py
Calendario de la temporada (partidos jugados y por jugar) -> data/raw/schedule/schedule_<temporada>.parquet

Fuentes probadas desde el PC (diciembre 2026):
  * cdn.nba.com/static/json/staticData/scheduleLeagueV2(_1).json -> 403 incluso con cabeceras de navegador.
  * nba_api.stats.endpoints.scheduleleaguev2 (stats.nba.com)        -> FUNCIONA (fuente principal).
  * Respaldo manual: --file con un CSV/JSON propio (columnas mínimas en REQUIRED).

Igual que la extracción, debe ejecutarse en el PC (stats.nba.com no responde desde AWS).

Uso (desde la raíz):
    python -m etl.schedule                       # temporada en curso
    python -m etl.schedule --season 2026-27
    python -m etl.schedule --file mi_calendario.csv --season 2026-27
"""
from __future__ import annotations

import argparse
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from etl.extract import current_season_start, season_label

RAW_DIR = Path("data/raw/schedule")
REQUIRED = ["GAME_ID", "GAME_DATE", "HOME_TEAM_ID", "AWAY_TEAM_ID"]
# prefijo del GAME_ID: 001 pretemporada, 002 temporada regular (incluye fase de grupos y cuartos/semis
# de la Copa NBA), 003 All-Star, 004 playoffs, 005 play-in, 006 final de la Copa NBA (no cuenta en la tabla)
SEASON_TYPE_BY_PREFIX = {"001": "Pre Season", "002": "Regular Season", "003": "All Star",
                         "004": "Playoffs", "005": "PlayIn", "006": "NBA Cup Final"}
STATUS = {1: "scheduled", 2: "live", 3: "final"}

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("schedule")


def normalize(raw: pd.DataFrame, season: str) -> pd.DataFrame:
    """Convierte la respuesta de ScheduleLeagueV2 a un esquema propio, pequeño y estable."""
    df = pd.DataFrame({
        "GAME_ID": raw["gameId"].astype(str).str.zfill(10),
        "GAME_DATE": pd.to_datetime(raw["gameDateEst"].str[:10]),          # fecha local (hora del Este)
        "GAME_TIME_UTC": pd.to_datetime(raw["gameDateTimeUTC"], utc=True, errors="coerce"),
        "STATUS": pd.to_numeric(raw["gameStatus"], errors="coerce").map(STATUS).fillna("unknown"),
        "HOME_TEAM_ID": pd.to_numeric(raw["homeTeam_teamId"], errors="coerce"),
        "AWAY_TEAM_ID": pd.to_numeric(raw["awayTeam_teamId"], errors="coerce"),
        "HOME_ABBR": raw["homeTeam_teamTricode"],
        "AWAY_ABBR": raw["awayTeam_teamTricode"],
        "HOME_PTS": pd.to_numeric(raw["homeTeam_score"], errors="coerce"),
        "AWAY_PTS": pd.to_numeric(raw["awayTeam_score"], errors="coerce"),
        "ARENA": raw.get("arenaName"),
        "CITY": raw.get("arenaCity"),
        "LABEL": raw.get("gameLabel", pd.Series("", index=raw.index)).fillna(""),
        "IS_NEUTRAL": raw.get("isNeutral", pd.Series(False, index=raw.index)).fillna(False).astype(bool),
    })
    return finalize(df, season)


def finalize(df: pd.DataFrame, season: str) -> pd.DataFrame:
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise SystemExit(f"Al calendario le faltan columnas: {missing}")
    df = df.copy()
    df["GAME_ID"] = df["GAME_ID"].astype(str).str.zfill(10)
    df["GAME_DATE"] = pd.to_datetime(df["GAME_DATE"])
    for c, default in (("STATUS", "scheduled"), ("HOME_ABBR", None), ("AWAY_ABBR", None), ("LABEL", ""),
                       ("IS_NEUTRAL", False)):
        if c not in df.columns:
            df[c] = default
    df["SEASON"] = season
    df["SEASON_TYPE"] = df["GAME_ID"].str[:3].map(SEASON_TYPE_BY_PREFIX).fillna("Other")
    # partidos sin equipos definidos (p. ej. cruces de playoffs o Copa aún por decidir) no se pueden predecir
    df = df.dropna(subset=["HOME_TEAM_ID", "AWAY_TEAM_ID"])
    df = df[(df["HOME_TEAM_ID"] > 0) & (df["AWAY_TEAM_ID"] > 0)]
    df[["HOME_TEAM_ID", "AWAY_TEAM_ID"]] = df[["HOME_TEAM_ID", "AWAY_TEAM_ID"]].astype("int64")
    df = df.drop_duplicates("GAME_ID", keep="last")
    df["EXTRACTED_AT"] = datetime.now(timezone.utc).isoformat()
    return df.sort_values(["GAME_DATE", "GAME_ID"]).reset_index(drop=True)


def fetch_schedule(season: str, retries: int = 4, pause: float = 2.0, timeout: int = 60) -> pd.DataFrame:
    from nba_api.stats.endpoints import scheduleleaguev2

    for attempt in range(1, retries + 1):
        try:
            raw = scheduleleaguev2.ScheduleLeagueV2(league_id="00", season=season, timeout=timeout)
            df = raw.get_data_frames()[0]
            if df.empty:
                raise RuntimeError("respuesta vacía")
            return normalize(df, season)
        except Exception as exc:                                    # red, 429/403 o formato inesperado
            wait = pause * attempt * 2
            log.warning("Intento %d/%d falló (%s: %s). Espero %.0fs", attempt, retries,
                        type(exc).__name__, exc, wait)
            time.sleep(wait)
    raise SystemExit("No se pudo descargar el calendario. Plan C: consíguelo en CSV/JSON con las columnas "
                     f"{REQUIRED} y ejecuta: python -m etl.schedule --file <archivo> --season {season}")


def load_file(path: Path, season: str) -> pd.DataFrame:
    df = pd.read_json(path) if path.suffix.lower() == ".json" else pd.read_csv(path, dtype={"GAME_ID": str})
    return finalize(df, season)


def schedule_path(season: str) -> Path:
    return RAW_DIR / f"schedule_{season}.parquet"


def load_schedule(season: str | None = None) -> pd.DataFrame:
    season = season or season_label(current_season_start())
    path = schedule_path(season)
    if not path.exists():
        raise SystemExit(f"Falta {path}. Ejecuta antes: python -m etl.schedule --season {season}")
    return pd.read_parquet(path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Calendario de la temporada")
    parser.add_argument("--season", default=None,
                        help="Temporada, p. ej. 2026-27 (por defecto la actual). Varias separadas por coma: "
                             "los calendarios pasados dan el local designado de partidos en sede neutral")
    parser.add_argument("--file", type=Path, default=None, help="CSV/JSON manual (plan C)")
    args = parser.parse_args()

    seasons = [s.strip() for s in (args.season or season_label(current_season_start())).split(",") if s.strip()]
    if args.file and len(seasons) > 1:
        parser.error("--file se usa con una sola temporada")
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for season in seasons[:-1]:          # temporadas extra: solo descargar y guardar
        fetch_schedule(season).to_parquet(schedule_path(season), index=False)
        print(f"Calendario {season} -> {schedule_path(season)}")
    season = seasons[-1]
    df = load_file(args.file, season) if args.file else fetch_schedule(season)
    df.to_parquet(schedule_path(season), index=False)

    print(f"\nCalendario {season}: {len(df)} partidos -> {schedule_path(season)}")
    print(pd.crosstab(df["SEASON_TYPE"], df["STATUS"]))
    upcoming = df[(df["STATUS"] == "scheduled") & (df["SEASON_TYPE"] == "Regular Season")]
    if not upcoming.empty:
        print(f"Próximo partido de temporada regular: {upcoming['GAME_DATE'].min().date()} | "
              f"último: {upcoming['GAME_DATE'].max().date()}")


if __name__ == "__main__":
    main()
