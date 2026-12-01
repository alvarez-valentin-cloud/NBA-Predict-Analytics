"""
etl/features.py
Ingeniería de características SIN data leakage.

Regla de oro: toda variable de un partido se calcula SOLO con partidos anteriores.
Se logra con shift(1) antes de cualquier media móvil o acumulada. Los resultados del
propio partido nunca entran en sus variables (hay pruebas automáticas en tests/).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

WINDOWS = (5, 10)

TEAM_ROLL_STATS = ["PTS", "OPP_PTS", "FG_PCT", "FG3_PCT", "OREB", "DREB", "REB", "AST",
                   "TOV", "PLUS_MINUS", "WIN", "OPP_FG_PCT"]
TEAM_SEASON_STATS = ["PTS", "OPP_PTS", "FG_PCT", "FG3_PCT", "REB", "AST", "TOV", "PLUS_MINUS", "WIN"]
GAME_DIFF_STATS = ["PTS_L10", "OPP_PTS_L10", "PLUS_MINUS_L10", "WIN_L10", "FG_PCT_L10",
                   "PTS_SEASON", "OPP_PTS_SEASON", "PLUS_MINUS_SEASON", "WIN_SEASON"]

PLAYER_ROLL_STATS = ["PTS", "REB", "AST", "PRA", "MIN", "FGA", "FG_PCT", "FG3A", "FG3_PCT",
                     "OREB", "DREB", "TOV"]
PLAYER_SEASON_STATS = ["PTS", "REB", "AST", "PRA", "MIN"]
VS_OPP_STATS = ["PTS", "REB", "AST", "PRA"]
HOME_AWAY_STATS = ["PTS", "REB", "AST", "PRA", "MIN"]
TEAM_CTX = ["PTS_L10", "OPP_PTS_L10", "OPP_FG_PCT_L10", "REB_L10", "AST_L10", "DAYS_SINCE_LAST", "B2B"]

GAME_META = ["GAME_ID", "GAME_DATE", "SEASON", "SEASON_TYPE", "HOME_TEAM_ID", "AWAY_TEAM_ID",
             "HOME_ABBR", "AWAY_ABBR", "SPLIT"]
GAME_TARGETS = ["HOME_WIN", "HOME_PTS", "AWAY_PTS", "MARGIN", "TOTAL"]
PLAYER_META = ["GAME_ID", "GAME_DATE", "SEASON", "SEASON_TYPE", "PLAYER_ID", "PLAYER_NAME",
               "TEAM_ID", "OPP_TEAM_ID", "IS_HOME", "IS_OUTLIER", "SPLIT"]
PLAYER_TARGETS = ["Y_PTS", "Y_REB", "Y_AST", "Y_PRA", "Y_MIN"]


# ----------------------------------------------------------------------------- bloques básicos
def grouped_roll(df: pd.DataFrame, by: list[str], col: str, window: int, min_periods: int) -> pd.Series:
    """Media móvil de los `window` partidos ANTERIORES (shift(1)) dentro de cada grupo."""
    shifted = df.groupby(by, sort=False)[col].shift(1)
    rolled = shifted.groupby([df[k] for k in by], sort=False).rolling(window, min_periods=min_periods).mean()
    rolled = rolled.reset_index(level=list(range(len(by))), drop=True)
    return rolled.reindex(df.index)


def prior_mean(df: pd.DataFrame, by: list[str], col: str) -> tuple[pd.Series, pd.Series]:
    """Media acumulada de partidos anteriores del grupo y cuántos fueron."""
    g = df.groupby(by, sort=False)[col]
    n = g.cumcount()
    mean = (g.cumsum() - df[col]) / n.replace(0, np.nan)
    return mean, n


def season_avg_shrunk(df: pd.DataFrame, key: str, col: str, k: int = 10) -> pd.Series:
    """
    Promedio de la temporada hasta el partido anterior, mezclado con el promedio de la
    temporada previa: (suma + k*previo) / (n + k). Con pocos partidos pesa la temporada
    anterior; con muchos, la actual. Resuelve el inicio de temporada.
    """
    by = [key, "SEASON"]
    g = df.groupby(by, sort=False)[col]
    n = g.cumcount().to_numpy()
    cur_sum = (g.cumsum() - df[col]).to_numpy()

    means = df.groupby(by, sort=False)[col].mean().reset_index().sort_values([key, "SEASON"])
    means["_prior"] = means.groupby(key)[col].shift(1)
    prior = df[[key, "SEASON"]].merge(means[[key, "SEASON", "_prior"]], on=[key, "SEASON"],
                                      how="left")["_prior"].to_numpy(dtype=float)
    with np.errstate(invalid="ignore", divide="ignore"):
        only_current = np.where(n > 0, cur_sum / n, np.nan)
        blended = (cur_sum + k * prior) / (n + k)
        out = np.where(np.isnan(prior), only_current, blended)
    return pd.Series(out, index=df.index)


# ----------------------------------------------------------------------------- equipos / partidos
def build_team_features(team_df: pd.DataFrame) -> pd.DataFrame:
    """Una fila por (partido, equipo) con variables previas al partido."""
    df = team_df.sort_values(["GAME_DATE", "GAME_ID", "TEAM_ID"]).reset_index(drop=True)
    feats = pd.DataFrame({
        "GAME_ID": df["GAME_ID"], "TEAM_ID": df["TEAM_ID"], "IS_HOME": df["IS_HOME"],
        "DAYS_SINCE_LAST": df["DAYS_SINCE_LAST"], "B2B": df["B2B"],
    })
    for col in TEAM_ROLL_STATS:
        for w in WINDOWS:
            feats[f"{col}_L{w}"] = grouped_roll(df, ["TEAM_ID"], col, w, min_periods=max(2, w // 2))
    for col in TEAM_SEASON_STATS:
        feats[f"{col}_SEASON"] = season_avg_shrunk(df, "TEAM_ID", col)
    feats["GAMES_PLAYED_SEASON"] = df.groupby(["TEAM_ID", "SEASON"], sort=False).cumcount()
    return feats


def add_h2h(games: pd.DataFrame) -> pd.DataFrame:
    """Historial de enfrentamientos directos previos (porcentaje de victorias del local)."""
    g = games.sort_values(["GAME_DATE", "GAME_ID"]).copy()
    lo = g[["HOME_TEAM_ID", "AWAY_TEAM_ID"]].min(axis=1)
    hi = g[["HOME_TEAM_ID", "AWAY_TEAM_ID"]].max(axis=1)
    g["_pair"] = lo.astype(str) + "_" + hi.astype(str)
    home_is_lo = g["HOME_TEAM_ID"] == lo
    g["_lo_win"] = np.where(home_is_lo, g["HOME_WIN"], 1 - g["HOME_WIN"])
    grp = g.groupby("_pair", sort=False)["_lo_win"]
    n = grp.cumcount()
    rate_lo = (grp.cumsum() - g["_lo_win"]) / n.replace(0, np.nan)
    g["H2H_GAMES"] = n
    g["HOME_H2H_WINRATE"] = np.where(home_is_lo, rate_lo, 1 - rate_lo)
    return g.drop(columns=["_pair", "_lo_win"])


def build_season_split_map(season_last_date: pd.Series, today=None, n_test: int = 2,
                           n_val: int = 1, live_days: int = 30) -> dict[str, str]:
    """
    Partición temporal por temporadas completas: train < val < test.
    La temporada en curso ('live') queda fuera del entrenamiento y solo sirve para inferencia.
    """
    today = pd.Timestamp(today or pd.Timestamp.today().normalize())
    seasons = sorted(season_last_date.index)
    live = [seasons[-1]] if (today - season_last_date[seasons[-1]]).days <= live_days else []
    complete = [s for s in seasons if s not in live]
    if len(complete) < n_test + n_val + 2:
        raise SystemExit(f"Se necesitan al menos {n_test + n_val + 2} temporadas completas; hay {len(complete)}. "
                         "Descarga más historial con python -m etl.extract")
    mapping = {}
    for s in complete[: -(n_test + n_val)]:
        mapping[s] = "train"
    for s in complete[-(n_test + n_val): -n_test]:
        mapping[s] = "val"
    for s in complete[-n_test:]:
        mapping[s] = "test"
    for s in live:
        mapping[s] = "live"
    return mapping


def build_game_features(games: pd.DataFrame, team_feats: pd.DataFrame, split_map: dict) -> pd.DataFrame:
    keep = [c for c in team_feats.columns if c not in ("GAME_ID", "TEAM_ID", "IS_HOME")]
    base = team_feats.drop(columns=["TEAM_ID"])
    home = base[base["IS_HOME"] == 1].drop(columns="IS_HOME").rename(columns={c: f"HOME_{c}" for c in keep})
    away = base[base["IS_HOME"] == 0].drop(columns="IS_HOME").rename(columns={c: f"AWAY_{c}" for c in keep})

    gf = add_h2h(games).merge(home, on="GAME_ID", how="left").merge(away, on="GAME_ID", how="left")
    for c in GAME_DIFF_STATS:
        gf[f"DIFF_{c}"] = gf[f"HOME_{c}"] - gf[f"AWAY_{c}"]
    gf["SPLIT"] = gf["SEASON"].map(split_map)
    return gf.sort_values(["GAME_DATE", "GAME_ID"]).reset_index(drop=True)


# ----------------------------------------------------------------------------- jugadores
def build_player_features(players: pd.DataFrame, team_feats: pd.DataFrame, split_map: dict) -> pd.DataFrame:
    """Una fila por (partido, jugador) con variables previas al partido y objetivos Y_*."""
    df = players.sort_values(["GAME_DATE", "GAME_ID", "PLAYER_ID"]).reset_index(drop=True)

    feats = df[["GAME_ID", "GAME_DATE", "SEASON", "SEASON_TYPE", "PLAYER_ID", "PLAYER_NAME",
                "TEAM_ID", "OPP_TEAM_ID", "IS_HOME", "IS_OUTLIER"]].copy()
    for c in ["PTS", "REB", "AST", "PRA", "MIN"]:
        feats[f"Y_{c}"] = df[c]

    for col in PLAYER_ROLL_STATS:
        for w in WINDOWS:
            feats[f"{col}_L{w}"] = grouped_roll(df, ["PLAYER_ID"], col, w, min_periods=max(2, w // 2))
    for col in PLAYER_SEASON_STATS:
        feats[f"{col}_SEASON"] = season_avg_shrunk(df, "PLAYER_ID", col)
    for col in VS_OPP_STATS:
        m, n = prior_mean(df, ["PLAYER_ID", "OPP_TEAM_ID"], col)
        feats[f"{col}_VS_OPP"] = m
    feats["VS_OPP_GAMES"] = df.groupby(["PLAYER_ID", "OPP_TEAM_ID"], sort=False).cumcount()
    for col in HOME_AWAY_STATS:
        m, _ = prior_mean(df, ["PLAYER_ID", "IS_HOME"], col)
        feats[f"{col}_SAME_VENUE"] = m   # promedio previo en el mismo tipo de sede (local o visitante)
    feats["PRIOR_GAMES"] = df.groupby("PLAYER_ID", sort=False).cumcount()
    gap = df.groupby("PLAYER_ID", sort=False)["GAME_DATE"].diff().dt.days
    feats["PLAYER_DAYS_SINCE_LAST"] = gap.fillna(30).clip(upper=30)

    # contexto del equipo propio y del rival (ya calculado con datos previos)
    own = team_feats[["GAME_ID", "TEAM_ID"] + TEAM_CTX].rename(columns={c: f"TEAM_{c}" for c in TEAM_CTX})
    opp = team_feats[["GAME_ID", "TEAM_ID"] + TEAM_CTX].rename(
        columns={"TEAM_ID": "OPP_TEAM_ID", **{c: f"OPPT_{c}" for c in TEAM_CTX}})
    feats = feats.merge(own, on=["GAME_ID", "TEAM_ID"], how="left")
    feats = feats.merge(opp, on=["GAME_ID", "OPP_TEAM_ID"], how="left")

    feats["SPLIT"] = feats["SEASON"].map(split_map)
    return feats.sort_values(["GAME_DATE", "GAME_ID", "PLAYER_ID"]).reset_index(drop=True)


def feature_catalog(game_feats: pd.DataFrame, player_feats: pd.DataFrame) -> dict:
    gcols = [c for c in game_feats.columns if c not in GAME_META + GAME_TARGETS]
    pcols = [c for c in player_feats.columns if c not in PLAYER_META + PLAYER_TARGETS]
    return {
        "game_model": {"targets": GAME_TARGETS, "features": gcols},
        "player_model": {"targets": PLAYER_TARGETS, "features": pcols},
    }
