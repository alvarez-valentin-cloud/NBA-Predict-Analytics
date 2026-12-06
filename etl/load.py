"""
etl/load.py
Orquesta el pipeline completo: raw -> processed -> features, y guarda los resultados.

Uso (desde la raíz del proyecto, en tu PC):
    python -m etl.load             # procesa y guarda en data/processed y data/features
    python -m etl.load --upload    # además sube ambas carpetas a S3
"""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import pandas as pd

from etl import features as F
from etl import transform as T

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("load")

PROCESSED_DIR = Path("data/processed")
FEATURES_DIR = Path("data/features")


def run_pipeline(teams_raw: pd.DataFrame, players_raw: pd.DataFrame, today=None,
                 home_map: dict[str, int] | None = None) -> dict:
    """Pipeline en memoria (sin disco): útil para pruebas. home_map: local designado (sedes neutrales)."""
    team_df, team_report = T.clean_team_logs(teams_raw, home_map)
    team_df = T.add_opponent_columns(team_df)
    games = T.build_games(team_df)
    player_df, player_report = T.clean_player_logs(players_raw, team_df)

    last_dates = games.groupby("SEASON")["GAME_DATE"].max()
    split_map = F.build_season_split_map(last_dates, today=today)

    team_feats = F.build_team_features(team_df)
    game_feats = F.build_game_features(games, team_feats, split_map)
    player_feats = F.build_player_features(player_df, team_feats, split_map)

    return {
        "team_games": team_df, "games": games, "player_games": player_df,
        "team_features": team_feats, "game_features": game_feats, "player_features": player_feats,
        "split_map": split_map,
        "quality_report": {"teams": team_report, "players": player_report,
                           "games": int(len(games)), "split_map": split_map},
        "catalog": F.feature_catalog(game_feats, player_feats),
    }


def save(result: dict, static_teams: pd.DataFrame) -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    FEATURES_DIR.mkdir(parents=True, exist_ok=True)

    result["team_games"].to_parquet(PROCESSED_DIR / "team_games.parquet", index=False)
    result["games"].to_parquet(PROCESSED_DIR / "games.parquet", index=False)
    result["player_games"].to_parquet(PROCESSED_DIR / "player_games.parquet", index=False)
    static_teams.to_parquet(PROCESSED_DIR / "teams.parquet", index=False)
    (PROCESSED_DIR / "quality_report.json").write_text(
        json.dumps(result["quality_report"], indent=2, default=str), encoding="utf-8")

    result["game_features"].to_parquet(FEATURES_DIR / "game_features.parquet", index=False)
    result["player_features"].to_parquet(FEATURES_DIR / "player_features.parquet", index=False)
    (FEATURES_DIR / "feature_catalog.json").write_text(
        json.dumps(result["catalog"], indent=2), encoding="utf-8")


def summarize(result: dict) -> None:
    gf, pf = result["game_features"], result["player_features"]
    print("\n=== Calidad de datos ===")
    print(json.dumps(result["quality_report"]["teams"], indent=2))
    print(json.dumps(result["quality_report"]["players"], indent=2))
    print("\n=== Partición temporal (temporada -> conjunto) ===")
    for season, split in sorted(result["split_map"].items()):
        print(f"  {season}: {split}")
    print("\n=== Filas por conjunto ===")
    print(pd.DataFrame({"partidos": gf["SPLIT"].value_counts(dropna=False),
                        "jugador-partido": pf["SPLIT"].value_counts(dropna=False)}).fillna(0).astype(int))
    print(f"\nVariables del modelo de partidos: {len(result['catalog']['game_model']['features'])}")
    print(f"Variables del modelo de jugadores: {len(result['catalog']['player_model']['features'])}")


def main() -> None:
    parser = argparse.ArgumentParser(description="ETL: raw -> processed -> features")
    parser.add_argument("--upload", action="store_true", help="Sube processed/ y features/ a S3")
    args = parser.parse_args()

    teams_raw, players_raw, static_teams = T.load_raw()
    log.info("Crudos: %d filas de equipos, %d de jugadores", len(teams_raw), len(players_raw))
    home_map = T.load_home_map()
    log.info("Calendarios: %d partidos con local designado (para sedes neutrales)", len(home_map))
    result = run_pipeline(teams_raw, players_raw, home_map=home_map)
    save(result, static_teams)
    summarize(result)

    if args.upload:
        from storage.s3_client import upload_dir
        upload_dir(str(PROCESSED_DIR), "processed")
        upload_dir(str(FEATURES_DIR), "features")
    log.info("Fase 3 completada")


if __name__ == "__main__":
    main()
