"""
etl/extract.py
Extrae datos históricos de la NBA con nba_api y los guarda en data/raw (Parquet).

IMPORTANTE: ejecutar en tu PC. stats.nba.com no responde desde AWS.

Uso (desde la raíz del proyecto):
    python -m etl.extract --start-year 2023   # prueba rápida
    python -m etl.extract                     # historial completo (2015 -> hoy)
    python -m etl.extract --force             # vuelve a descargar todo
"""
from __future__ import annotations

import argparse
import logging
import time
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd
from nba_api.stats.endpoints import leaguegamelog
from nba_api.stats.static import players, teams

RAW_DIR = Path("data/raw")
SEASON_TYPES = {"regular": "Regular Season", "playoffs": "Playoffs"}
LEVELS = {"team": "T", "player": "P"}

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("extract")


def season_label(start_year: int) -> str:
    """2023 -> '2023-24'."""
    return f"{start_year}-{str(start_year + 1)[-2:]}"


def current_season_start(today: date | None = None) -> int:
    """La temporada NBA empieza en octubre."""
    today = today or date.today()
    return today.year if today.month >= 10 else today.year - 1


def fetch_game_log(
    season: str,
    season_type: str,
    level_code: str,
    retries: int = 4,
    pause: float = 2.0,
    timeout: int = 60,
) -> pd.DataFrame:
    """Descarga un game log completo de liga con reintentos y pausas."""
    for attempt in range(1, retries + 1):
        try:
            endpoint = leaguegamelog.LeagueGameLog(
                season=season,
                season_type_all_star=season_type,
                player_or_team_abbreviation=level_code,
                timeout=timeout,
            )
            df = endpoint.get_data_frames()[0]
            time.sleep(pause)
            return df
        except Exception as exc:
            wait = pause * attempt * 2
            log.warning(
                "Intento %d/%d falló (%s). Espero %.0fs",
                attempt,
                retries,
                type(exc).__name__,
                wait,
            )
            time.sleep(wait)
    raise RuntimeError(f"No se pudo descargar {season} | {season_type} | {level_code}")


def extract_game_logs(start_year: int, end_year: int, force: bool = False) -> None:
    current = current_season_start()
    for year in range(start_year, end_year + 1):
        season = season_label(year)
        for level_name, level_code in LEVELS.items():
            out_dir = RAW_DIR / f"{level_name}_game_logs"
            out_dir.mkdir(parents=True, exist_ok=True)
            for type_key, type_name in SEASON_TYPES.items():
                path = out_dir / f"{season}_{type_key}.parquet"
                if path.exists() and not (force or year == current):
                    log.info("Ya existe %s, omitido", path.name)
                    continue
                log.info("Descargando %s | %s | %s", level_name, season, type_name)
                df = fetch_game_log(season, type_name, level_code)
                if df.empty:
                    log.info("Sin datos todavía para %s en %s", type_name, season)
                    continue
                df["SEASON"] = season
                df["SEASON_TYPE"] = type_name
                df["EXTRACTED_AT"] = datetime.now(timezone.utc).isoformat()
                df.to_parquet(path, index=False)
                log.info("Guardado %s (%d filas)", path, len(df))


def extract_static() -> None:
    """Equipos y jugadores: datos de referencia incluidos en el paquete (sin red)."""
    out_dir = RAW_DIR / "static"
    out_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(teams.get_teams()).to_parquet(out_dir / "teams.parquet", index=False)
    pd.DataFrame(players.get_players()).to_parquet(out_dir / "players.parquet", index=False)
    log.info("Guardados equipos y jugadores en %s", out_dir)


def main() -> None:
    parser = argparse.ArgumentParser(description="Extracción de datos NBA")
    parser.add_argument("--start-year", type=int, default=2015, help="Año de inicio de la primera temporada")
    parser.add_argument("--end-year", type=int, default=None, help="Año de inicio de la última temporada")
    parser.add_argument("--force", action="store_true", help="Volver a descargar aunque exista")
    args = parser.parse_args()

    end_year = args.end_year or current_season_start()
    extract_static()
    extract_game_logs(args.start_year, end_year, args.force)
    log.info("Extracción terminada")


if __name__ == "__main__":
    main()
