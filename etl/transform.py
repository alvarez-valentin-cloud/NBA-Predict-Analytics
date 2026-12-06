"""
etl/transform.py
Limpieza y validación de los datos crudos (data/raw -> data/processed).

Qué hace:
  1. Valida que existan las columnas esperadas.
  2. Elimina duplicados y filas incompletas.
  3. Construye la tabla de partidos (una fila por partido).
  4. Marca local/visitante, días de descanso y back-to-back.
  5. Marca valores atípicos (se marcan, NO se borran: un partido de 60 puntos es real).

La normalización (StandardScaler) NO se hace aquí: se hace dentro del pipeline de
entrenamiento, ajustada solo con datos de entrenamiento, para evitar data leakage.
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

log = logging.getLogger("transform")

RAW_DIR = Path("data/raw")

NUMERIC_BOX = ["FGM", "FGA", "FG3M", "FG3A", "FTM", "FTA", "OREB", "DREB", "REB",
               "AST", "STL", "BLK", "TOV", "PF", "PTS", "PLUS_MINUS"]
TEAM_COLS = ["GAME_ID", "GAME_DATE", "TEAM_ID", "TEAM_ABBREVIATION", "MATCHUP",
             "SEASON", "SEASON_TYPE"] + NUMERIC_BOX
PLAYER_COLS = ["GAME_ID", "GAME_DATE", "PLAYER_ID", "PLAYER_NAME", "TEAM_ID",
               "TEAM_ABBREVIATION", "MATCHUP", "MIN", "SEASON", "SEASON_TYPE"] + NUMERIC_BOX
OPP_STATS = ["PTS", "FG_PCT", "FG3_PCT", "REB", "TOV"]


# ----------------------------------------------------------------------------- utilidades
def _read_parquets(folder: Path) -> pd.DataFrame:
    files = sorted(folder.glob("*.parquet"))
    if not files:
        raise SystemExit(f"No hay archivos Parquet en {folder}. Ejecuta antes: python -m etl.extract")
    return pd.concat((pd.read_parquet(f) for f in files), ignore_index=True)


def _require(df: pd.DataFrame, cols: list[str], name: str) -> None:
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise SystemExit(f"Faltan columnas en {name}: {missing}\nColumnas disponibles: {list(df.columns)}")


def _parse_minutes(series: pd.Series) -> pd.Series:
    """Acepta minutos numéricos (34.0) o texto 'MM:SS' ('34:12')."""
    as_text = series.astype("string")
    has_colon = as_text.str.contains(":", regex=False, na=False)
    out = pd.to_numeric(series.where(~has_colon), errors="coerce").astype("float64")
    if has_colon.any():
        parts = as_text[has_colon].str.split(":", expand=True)
        out.loc[has_colon] = pd.to_numeric(parts[0]) + pd.to_numeric(parts[1]) / 60.0
    return out


def load_raw(raw_dir: Path = RAW_DIR):
    teams = _read_parquets(raw_dir / "team_game_logs")
    players = _read_parquets(raw_dir / "player_game_logs")
    static_teams = pd.read_parquet(raw_dir / "static" / "teams.parquet")
    return teams, players, static_teams


# ----------------------------------------------------------------------------- equipos
def load_home_map(schedule_dir: Path = RAW_DIR / "schedule") -> dict[str, int]:
    """GAME_ID -> equipo local designado, de todos los calendarios descargados (etl.schedule)."""
    files = sorted(schedule_dir.glob("schedule_*.parquet"))
    if not files:
        return {}
    s = pd.concat([pd.read_parquet(f, columns=["GAME_ID", "HOME_TEAM_ID"]) for f in files], ignore_index=True)
    return dict(zip(s["GAME_ID"].astype(str), s["HOME_TEAM_ID"].astype(int)))


def clean_team_logs(raw: pd.DataFrame, home_map: dict[str, int] | None = None) -> tuple[pd.DataFrame, dict]:
    """
    home_map (opcional): GAME_ID -> local designado según el calendario. Se usa solo cuando el texto de MATCHUP no
    distingue local y visitante (sede neutral: NBA.com escribe "@" para ambos equipos).
    """
    _require(raw, TEAM_COLS, "team_game_logs")
    df = raw.copy()
    report = {"rows_raw": int(len(df))}

    df["GAME_DATE"] = pd.to_datetime(df["GAME_DATE"])
    df[NUMERIC_BOX] = df[NUMERIC_BOX].apply(pd.to_numeric, errors="coerce")

    n = len(df)
    df = df.drop_duplicates(subset=["GAME_ID", "TEAM_ID"], keep="last")
    report["duplicates_removed"] = int(n - len(df))

    n = len(df)
    df = df.dropna(subset=["PTS", "FGM", "FGA", "REB", "AST", "TOV"])
    report["rows_missing_core_stats"] = int(n - len(df))

    # partidos EN CURSO al momento de la extracción: llegan con estadísticas parciales y WL vacío.
    # Se descartan (sus jugadores caen después al no tener contexto de equipo).
    n = len(df)
    if "WL" in df.columns:
        df = df[df["WL"].isin(["W", "L"])]
    report["rows_unfinished_games"] = int(n - len(df))

    # cada partido debe tener exactamente dos filas (una por equipo)
    count = df.groupby("GAME_ID")["TEAM_ID"].transform("count")
    report["rows_incomplete_games"] = int((count != 2).sum())
    df = df[count == 2].copy()

    # local = 'BOS vs. NYK'  |  visitante = 'BOS @ NYK'
    df["IS_HOME"] = df["MATCHUP"].str.contains("vs.", regex=False).astype(int)
    ok = df.groupby("GAME_ID")["IS_HOME"].transform("sum") == 1
    fixable = ~ok & df["GAME_ID"].astype(str).isin(home_map or {})
    if fixable.any():   # sede neutral: el local es el designado en el calendario
        designated = df.loc[fixable, "GAME_ID"].astype(str).map(home_map)
        df.loc[fixable, "IS_HOME"] = (df.loc[fixable, "TEAM_ID"].astype(int) == designated).astype(int)
        ok = df.groupby("GAME_ID")["IS_HOME"].transform("sum") == 1
    report["rows_home_from_schedule"] = int((fixable & ok).sum())
    report["rows_bad_home_away"] = int((~ok).sum())
    df = df[ok].copy()

    # porcentajes recalculados (evita nulos cuando no hay intentos)
    for made, att, pct in [("FGM", "FGA", "FG_PCT"), ("FG3M", "FG3A", "FG3_PCT"), ("FTM", "FTA", "FT_PCT")]:
        df[pct] = np.where(df[att] > 0, df[made] / df[att].replace(0, np.nan), 0.0)

    df = df.sort_values(["GAME_DATE", "GAME_ID", "TEAM_ID"]).reset_index(drop=True)

    # descanso: días desde el partido anterior del equipo (7 = 7 o más / sin dato)
    gap = df.groupby("TEAM_ID")["GAME_DATE"].diff().dt.days
    df["DAYS_SINCE_LAST"] = gap.fillna(7).clip(upper=7).astype(int)
    df["B2B"] = (df["DAYS_SINCE_LAST"] == 1).astype(int)

    report["rows_clean"] = int(len(df))
    return df, report


def add_opponent_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Agrega estadísticas del rival en el mismo partido y el indicador WIN."""
    opp = df[["GAME_ID", "TEAM_ID"] + OPP_STATS].rename(
        columns={"TEAM_ID": "OPP_TEAM_ID", **{c: f"OPP_{c}" for c in OPP_STATS}})
    out = df.merge(opp, on="GAME_ID", how="left")
    out = out[out["TEAM_ID"] != out["OPP_TEAM_ID"]].copy()
    out["WIN"] = (out["PTS"] > out["OPP_PTS"]).astype(int)
    return out.sort_values(["GAME_DATE", "GAME_ID", "TEAM_ID"]).reset_index(drop=True)


def build_games(team_df: pd.DataFrame) -> pd.DataFrame:
    """Una fila por partido, con local, visitante y resultado."""
    home = team_df[team_df["IS_HOME"] == 1][
        ["GAME_ID", "GAME_DATE", "SEASON", "SEASON_TYPE", "TEAM_ID", "TEAM_ABBREVIATION", "PTS"]
    ].rename(columns={"TEAM_ID": "HOME_TEAM_ID", "TEAM_ABBREVIATION": "HOME_ABBR", "PTS": "HOME_PTS"})
    away = team_df[team_df["IS_HOME"] == 0][["GAME_ID", "TEAM_ID", "TEAM_ABBREVIATION", "PTS"]].rename(
        columns={"TEAM_ID": "AWAY_TEAM_ID", "TEAM_ABBREVIATION": "AWAY_ABBR", "PTS": "AWAY_PTS"})
    games = home.merge(away, on="GAME_ID", how="inner")
    games["HOME_WIN"] = (games["HOME_PTS"] > games["AWAY_PTS"]).astype(int)
    games["MARGIN"] = games["HOME_PTS"] - games["AWAY_PTS"]
    games["TOTAL"] = games["HOME_PTS"] + games["AWAY_PTS"]
    return games.sort_values(["GAME_DATE", "GAME_ID"]).reset_index(drop=True)


# ----------------------------------------------------------------------------- jugadores
def flag_outliers(df: pd.DataFrame, cols=("PTS", "REB", "AST", "MIN"),
                  threshold: float = 4.0, min_games: int = 10) -> pd.Series:
    """
    Z-score robusto (mediana y MAD) dentro de cada jugador-temporada.
    Marca partidos muy alejados de lo normal PARA ESE JUGADOR. No elimina nada.
    """
    keys = [df["PLAYER_ID"], df["SEASON"]]
    size = df.groupby(["PLAYER_ID", "SEASON"])["PTS"].transform("size")
    flag = pd.Series(False, index=df.index)
    for c in cols:
        med = df.groupby(["PLAYER_ID", "SEASON"])[c].transform("median")
        mad = (df[c] - med).abs().groupby(keys).transform("median")
        z = 0.6745 * (df[c] - med) / mad.replace(0, np.nan)
        flag |= (z.abs() > threshold) & (size >= min_games)
    return flag.astype(int)


def clean_player_logs(raw: pd.DataFrame, team_df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    _require(raw, PLAYER_COLS, "player_game_logs")
    df = raw.copy()
    report = {"rows_raw": int(len(df))}

    df["GAME_DATE"] = pd.to_datetime(df["GAME_DATE"])
    df[NUMERIC_BOX] = df[NUMERIC_BOX].apply(pd.to_numeric, errors="coerce")
    df["MIN"] = _parse_minutes(df["MIN"])

    n = len(df)
    df = df.drop_duplicates(subset=["GAME_ID", "PLAYER_ID"], keep="last")
    report["duplicates_removed"] = int(n - len(df))

    n = len(df)
    df = df.dropna(subset=["MIN", "PTS", "REB", "AST", "FGA", "FGM"])
    df = df[df["MIN"] > 0]
    report["rows_missing_or_zero_minutes"] = int(n - len(df))

    # reglas de validez física (errores de captura, no rendimientos extremos)
    invalid = ((df["PTS"] < 0) | (df["REB"] < 0) | (df["AST"] < 0) | (df["MIN"] > 70)
               | (df["FGM"] > df["FGA"]) | (df["FG3M"] > df["FG3A"]) | (df["FTM"] > df["FTA"]))
    report["rows_invalid_removed"] = int(invalid.sum())
    df = df[~invalid].copy()

    # consistencia: PTS = 2*FGM + FG3M + FTM (solo se reporta)
    report["rows_points_inconsistent"] = int((df["PTS"] != 2 * df["FGM"] + df["FG3M"] + df["FTM"]).sum())

    for made, att, pct in [("FGM", "FGA", "FG_PCT"), ("FG3M", "FG3A", "FG3_PCT"), ("FTM", "FTA", "FT_PCT")]:
        df[pct] = np.where(df[att] > 0, df[made] / df[att].replace(0, np.nan), 0.0)
    df["PRA"] = df["PTS"] + df["REB"] + df["AST"]

    # rival y localía tomados de la tabla de equipos (más confiable que el texto de MATCHUP)
    ctx = team_df[["GAME_ID", "TEAM_ID", "OPP_TEAM_ID", "IS_HOME"]]
    n = len(df)
    df = df.merge(ctx, on=["GAME_ID", "TEAM_ID"], how="inner")
    report["rows_without_team_context"] = int(n - len(df))

    df = df.sort_values(["GAME_DATE", "GAME_ID", "PLAYER_ID"]).reset_index(drop=True)
    df["IS_OUTLIER"] = flag_outliers(df)
    report["outliers_flagged_not_removed"] = int(df["IS_OUTLIER"].sum())
    report["rows_clean"] = int(len(df))
    return df, report
