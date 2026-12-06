"""
models/inference.py
Predicciones de PRÓXIMOS partidos (temporada en curso) con los modelos guardados.

Cómo se construyen las variables sin leakage
--------------------------------------------
Se reutilizan EXACTAMENTE las funciones de etl/features.py: al historial real se le añade una fila
"futura" por equipo / jugador con estadísticas en cero, se calculan las variables y se conservan solo
esas filas. Como todas las variables usan shift(1) o "acumulado menos el propio partido", la fila futura
solo ve partidos anteriores y el cero de relleno nunca entra en sus variables.

  * Si un equipo tiene varios partidos en el horizonte, cada uno se trata como "su próximo partido"
    con la información disponible HOY (no se inventan resultados intermedios). Lo que sí cambia por
    partido sale del calendario: rival, localía, días de descanso y back-to-back.
  * Plantilla probable: jugadores cuyo último partido fue con ese equipo dentro de sus últimos
    `--recent-games` partidos, y que cumplen los filtros del entrenamiento (rotación).
  * NO se modelan lesiones, descansos ni bajas de último minuto (no hay fuente gratuita y fiable).

Uso (desde la raíz, en el PC):
    python -m etl.extract --start-year 2026 ; python -m etl.load ; python -m etl.schedule   # datos al día
    python -m models.inference                  # partidos de los próximos 3 días
    python -m models.inference --days 7 --start 2026-12-06
    python -m models.inference --upload         # además sube data/predictions/<fecha>/ a S3 predictions/
"""
from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy import stats

from etl import features as F

PROCESSED_DIR = Path("data/processed")
SAVED_DIR = Path("models/saved")
PRED_DIR = Path("data/predictions")

MIN_MU = 0.05
CONFIDENCE_THRESHOLD = 0.70       # decisión del proyecto: dos niveles amplios (ver CLAUDE.md)
NEXT_PREFIX = "NEXT_"

TEAM_STAT_COLS = sorted(set(F.TEAM_ROLL_STATS) | set(F.TEAM_SEASON_STATS))
PLAYER_STAT_COLS = sorted(set(F.PLAYER_ROLL_STATS) | set(F.PLAYER_SEASON_STATS) | set(F.VS_OPP_STATS)
                          | set(F.HOME_AWAY_STATS))
PLAYER_TARGET_COLS = [c.removeprefix("Y_") for c in F.PLAYER_TARGETS]

DISCLAIMER = ("Proyecciones estadísticas con fines educativos. No son certezas ni recomendaciones de apuesta. "
              "No se modelan lesiones, descansos ni bajas de último minuto; la plantilla es la probable según "
              "los partidos recientes.")


# ============================================================================= calendario
def select_upcoming(schedule: pd.DataFrame, as_of: pd.Timestamp, start: pd.Timestamp, days: int) -> pd.DataFrame:
    """Partidos de temporada regular por jugar en [start, start + days) y posteriores a los datos."""
    s = schedule[(schedule["SEASON_TYPE"] == "Regular Season") & (schedule["STATUS"] == "scheduled")]
    end = start + pd.Timedelta(days=days)
    s = s[(s["GAME_DATE"] >= start) & (s["GAME_DATE"] < end) & (s["GAME_DATE"] > as_of)]
    return s.sort_values(["GAME_DATE", "GAME_ID"]).reset_index(drop=True)


def upcoming_long(upcoming: pd.DataFrame, known_dates: pd.DataFrame) -> pd.DataFrame:
    """
    Una fila por (partido, equipo) con rival, localía, orden dentro del horizonte (SLOT) y descanso.
    known_dates: TEAM_ID y GAME_DATE de partidos ya jugados (historial + calendario finalizado).
    """
    home = upcoming.assign(TEAM_ID=upcoming["HOME_TEAM_ID"], OPP_TEAM_ID=upcoming["AWAY_TEAM_ID"], IS_HOME=1)
    away = upcoming.assign(TEAM_ID=upcoming["AWAY_TEAM_ID"], OPP_TEAM_ID=upcoming["HOME_TEAM_ID"], IS_HOME=0)
    long = pd.concat([home, away], ignore_index=True)[
        ["GAME_ID", "GAME_DATE", "SEASON", "TEAM_ID", "OPP_TEAM_ID", "IS_HOME"]]
    long = long.sort_values(["TEAM_ID", "GAME_DATE", "GAME_ID"]).reset_index(drop=True)
    long["SLOT"] = long.groupby("TEAM_ID").cumcount() + 1

    # descanso igual que en etl/transform.py: días desde el partido anterior del equipo (tope 7)
    dates = pd.concat([known_dates[["TEAM_ID", "GAME_DATE"]], long[["TEAM_ID", "GAME_DATE"]]])
    dates = dates.drop_duplicates().sort_values(["TEAM_ID", "GAME_DATE"])
    dates["GAP"] = dates.groupby("TEAM_ID")["GAME_DATE"].diff().dt.days
    long = long.merge(dates, on=["TEAM_ID", "GAME_DATE"], how="left")
    long["DAYS_SINCE_LAST"] = long["GAP"].fillna(7).clip(upper=7).astype(int)
    long["B2B"] = (long["DAYS_SINCE_LAST"] == 1).astype(int)
    return long


# ============================================================================= variables de equipos y partidos
def team_snapshot(team_df: pd.DataFrame, season: str) -> pd.DataFrame:
    """Variables de cada equipo 'para su próximo partido' con todo lo jugado hasta hoy."""
    team_ids = team_df.loc[team_df["SEASON"] == season, "TEAM_ID"].unique()
    synth = pd.DataFrame({"TEAM_ID": team_ids, "GAME_ID": [f"{NEXT_PREFIX}{t}" for t in team_ids],
                          "GAME_DATE": team_df["GAME_DATE"].max() + pd.Timedelta(days=1), "SEASON": season,
                          "IS_HOME": 0, "DAYS_SINCE_LAST": 0, "B2B": 0, **{c: 0.0 for c in TEAM_STAT_COLS}})
    feats = F.build_team_features(pd.concat([team_df, synth], ignore_index=True))
    return feats[feats["GAME_ID"].str.startswith(NEXT_PREFIX)].reset_index(drop=True)


def future_team_features(snapshot: pd.DataFrame, long: pd.DataFrame) -> pd.DataFrame:
    """Mismo esquema que F.build_team_features, para cada (partido futuro, equipo)."""
    snap = snapshot.drop(columns=["GAME_ID", "IS_HOME", "DAYS_SINCE_LAST", "B2B"])
    ft = long[["GAME_ID", "TEAM_ID", "IS_HOME", "DAYS_SINCE_LAST", "B2B", "SLOT"]].merge(snap, on="TEAM_ID", how="left")
    ft["GAMES_PLAYED_SEASON"] = ft["GAMES_PLAYED_SEASON"] + ft["SLOT"] - 1
    return ft


def future_game_features(games_hist: pd.DataFrame, upcoming: pd.DataFrame, fteam: pd.DataFrame) -> pd.DataFrame:
    """Variables de partido con F.build_game_features (incluye historial directo) para cada partido futuro."""
    cols = ["GAME_ID", "GAME_DATE", "SEASON", "SEASON_TYPE", "HOME_TEAM_ID", "AWAY_TEAM_ID", "HOME_ABBR",
            "AWAY_ABBR", "HOME_WIN"]
    pair_hist = games_hist[cols].assign(
        _PAIR=games_hist[["HOME_TEAM_ID", "AWAY_TEAM_ID"]].min(axis=1).astype(str) + "_"
        + games_hist[["HOME_TEAM_ID", "AWAY_TEAM_ID"]].max(axis=1).astype(str))
    tf = fteam.drop(columns="SLOT")
    out = []
    for _, g in upcoming.iterrows():
        pair = f"{min(g.HOME_TEAM_ID, g.AWAY_TEAM_ID)}_{max(g.HOME_TEAM_ID, g.AWAY_TEAM_ID)}"
        hist = pair_hist[pair_hist["_PAIR"] == pair].drop(columns="_PAIR")
        row = pd.DataFrame([{**{c: g.get(c) for c in cols if c != "HOME_WIN"}, "HOME_WIN": 0}])  # 0 = relleno
        gf = F.build_game_features(pd.concat([hist, row], ignore_index=True), tf[tf["GAME_ID"] == g.GAME_ID], {})
        out.append(gf[gf["GAME_ID"] == g.GAME_ID])
    gf = pd.concat(out, ignore_index=True).drop(columns=["HOME_WIN", "SPLIT"])
    return gf


# ============================================================================= jugadores
def probable_rosters(player_df: pd.DataFrame, team_df: pd.DataFrame, recent_games: int = 5) -> pd.DataFrame:
    """Jugadores cuyo último partido fue con su equipo actual dentro de los últimos `recent_games` del equipo."""
    recent = (team_df.sort_values(["GAME_DATE", "GAME_ID"]).groupby("TEAM_ID").tail(recent_games)
              [["GAME_ID", "TEAM_ID"]])
    last = player_df.sort_values(["GAME_DATE", "GAME_ID"]).groupby("PLAYER_ID").tail(1)
    roster = last.merge(recent, on=["GAME_ID", "TEAM_ID"], how="inner")
    return roster[["PLAYER_ID", "PLAYER_NAME", "TEAM_ID", "GAME_DATE"]].rename(
        columns={"GAME_DATE": "LAST_GAME_DATE"}).reset_index(drop=True)


def future_player_features(player_df: pd.DataFrame, long: pd.DataFrame, rosters: pd.DataFrame,
                           fteam: pd.DataFrame) -> pd.DataFrame:
    """Variables de jugador con F.build_player_features; una pasada por SLOT (cada fila futura es la última)."""
    cand = rosters.drop(columns="LAST_GAME_DATE").merge(
        long[["GAME_ID", "GAME_DATE", "SEASON", "TEAM_ID", "OPP_TEAM_ID", "IS_HOME", "SLOT", "GAP"]], on="TEAM_ID")
    hist = player_df[player_df["PLAYER_ID"].isin(cand["PLAYER_ID"])]
    team_ctx = fteam[["GAME_ID", "TEAM_ID"] + F.TEAM_CTX]
    out = []
    for slot, c in cand.groupby("SLOT"):
        synth = c.drop(columns=["SLOT", "GAP"]).assign(SEASON_TYPE="Regular Season", IS_OUTLIER=0,
                                                       **{s: 0.0 for s in PLAYER_STAT_COLS})
        pf = F.build_player_features(pd.concat([hist, synth], ignore_index=True), team_ctx, {})
        pf = pf.merge(c[["GAME_ID", "PLAYER_ID", "SLOT", "GAP"]], on=["GAME_ID", "PLAYER_ID"], how="inner")
        if slot > 1:   # entre partidos futuros: el anterior es el partido previo del calendario
            pf["PRIOR_GAMES"] = pf["PRIOR_GAMES"] + slot - 1
            pf["PLAYER_DAYS_SINCE_LAST"] = pf["GAP"].fillna(30).clip(upper=30)
        out.append(pf)
    pf = pd.concat(out, ignore_index=True)
    return pf.drop(columns=[c for c in F.PLAYER_TARGETS + ["SPLIT", "GAP"] if c in pf.columns])


# ============================================================================= predicción
def historical_confidence(test_preds: pd.DataFrame, threshold: float = CONFIDENCE_THRESHOLD) -> dict:
    """Acierto histórico (test, temporadas no vistas) del favorito del modelo en cada nivel de confianza."""
    p_fav = np.maximum(test_preds["P_HOME"], 1 - test_preds["P_HOME"])
    hit = ((test_preds["P_HOME"] >= 0.5).astype(int) == test_preds["HOME_WIN"]).astype(float)
    out = {}
    for level, mask in (("alta", p_fav >= threshold), ("media", p_fav < threshold)):
        out[level] = {"accuracy": float(hit[mask].mean()), "n_games": int(mask.sum())}
    return out


def predict_games(bundle: dict, gf: pd.DataFrame, confidence: dict) -> pd.DataFrame:
    X = gf[bundle["features"]]
    margin = bundle["margin_model"].predict(X)
    total = bundle["total_model"].predict(X)
    if bundle["win_model"] is None:                                    # win_source == "margin_normal"
        raw = stats.norm.cdf(margin / bundle["margin_sigma"])
    else:
        raw = bundle["win_model"].predict_proba(X)[:, 1]
    p_home = bundle["calibrator"].predict(raw)
    p_fav = np.maximum(p_home, 1 - p_home)
    level = np.where(p_fav >= CONFIDENCE_THRESHOLD, "alta", "media")
    return pd.DataFrame({
        "GAME_ID": gf["GAME_ID"], "GAME_DATE": gf["GAME_DATE"], "SEASON": gf["SEASON"],
        "HOME_TEAM_ID": gf["HOME_TEAM_ID"], "AWAY_TEAM_ID": gf["AWAY_TEAM_ID"],
        "HOME_ABBR": gf["HOME_ABBR"], "AWAY_ABBR": gf["AWAY_ABBR"],
        "P_HOME_WIN": p_home, "P_AWAY_WIN": 1 - p_home,
        "FAVORITE": np.where(p_home >= 0.5, gf["HOME_ABBR"], gf["AWAY_ABBR"]),
        "CONFIDENCE": level,
        "CONFIDENCE_HIST_ACCURACY": [confidence[lv]["accuracy"] for lv in level],
        "MARGIN_PRED": margin, "TOTAL_PRED": total,
        "HOME_PTS_PRED": (total + margin) / 2, "AWAY_PTS_PRED": (total - margin) / 2,
        "HOME_DAYS_REST": gf["HOME_DAYS_SINCE_LAST"], "AWAY_DAYS_REST": gf["AWAY_DAYS_SINCE_LAST"],
    })


def display_season_averages(player_df: pd.DataFrame, rows: pd.DataFrame) -> pd.DataFrame:
    """
    Promedio simple de la temporada (partidos de esa temporada antes de la fecha) para MOSTRAR. La variable del
    modelo *_SEASON es otra cosa: se mezcla con la temporada anterior (etl.features.season_avg_shrunk) y no debe
    presentarse como "promedio de la temporada".
    """
    cols = [c for c in F.PLAYER_SEASON_STATS if c in player_df.columns]
    keys = rows[["PLAYER_ID", "SEASON", "GAME_DATE"]].drop_duplicates()
    hist = player_df[player_df["PLAYER_ID"].isin(keys["PLAYER_ID"])][["PLAYER_ID", "SEASON", "GAME_DATE"] + cols]
    m = keys.merge(hist, on=["PLAYER_ID", "SEASON"], how="left", suffixes=("", "_H"))
    m = m[m["GAME_DATE_H"] < m["GAME_DATE"]]
    avg = m.groupby(["PLAYER_ID", "SEASON", "GAME_DATE"])[cols].mean().add_suffix("_SEASON").reset_index()
    out = rows.drop(columns=[f"{c}_SEASON" for c in cols if f"{c}_SEASON" in rows.columns])
    return out.merge(avg, on=["PLAYER_ID", "SEASON", "GAME_DATE"], how="left")


def predict_players(bundle: dict, pf: pd.DataFrame, n_sims: int = 10000, seed: int = 0,
                    player_df: pd.DataFrame | None = None) -> tuple[pd.DataFrame, dict]:
    """
    Proyecciones y probabilidades (línea por defecto = proyección redondeada a X.5). Con player_df, las columnas
    de contexto *_SEASON son el promedio simple de la temporada (ver display_season_averages).
    """
    filt = bundle["filters"]
    keep = (pf["PRIOR_GAMES"] >= filt["min_prior_games"]) & (pf["MIN_L10"] >= filt["rotation_min_l10"])
    excluded = {"no_rotation_or_short_history": int((~keep).sum())}
    pf = pf[keep].reset_index(drop=True)
    dist = bundle["dist"]
    # contexto que pide el dashboard: L5, L10, temporada, vs rival, misma sede (local/visitante) y minutos
    context = [f"{s}_{suf}" for s in ("PTS", "REB", "AST", "PRA") for suf in ("L5", "L10", "SEASON", "VS_OPP",
                                                                              "SAME_VENUE")]
    context += ["MIN_L5", "MIN_L10", "MIN_SEASON", "MIN_SAME_VENUE", "VS_OPP_GAMES"]
    out = pf[["GAME_ID", "GAME_DATE", "SEASON", "PLAYER_ID", "PLAYER_NAME", "TEAM_ID", "OPP_TEAM_ID", "IS_HOME",
              "PRIOR_GAMES", "PLAYER_DAYS_SINCE_LAST"] + context].copy()
    mus = {}
    for s, model in bundle["models"].items():
        mus[s] = np.clip(model.predict(pf[bundle["features"]]), MIN_MU, None)
        line = np.floor(mus[s]) + 0.5
        over, under, _ = dist.probs(s, mus[s], line)
        out[f"{s}_PRED"] = mus[s]
        for q in (10, 50, 90):
            out[f"{s}_Q{q}"] = dist.quantile(s, mus[s], q / 100)
        out[f"{s}_LINE"], out[f"{s}_P_OVER"], out[f"{s}_P_UNDER"] = line, over, under
    sims = dist.simulate(mus["PTS"], mus["REB"], mus["AST"], n_sims=n_sims, seed=seed)["PRA"]
    out["PRA_PRED"] = mus["PTS"] + mus["REB"] + mus["AST"]
    for q in (10, 50, 90):
        out[f"PRA_Q{q}"] = np.quantile(sims, q / 100, axis=1)
    out["PRA_LINE"] = np.floor(out["PRA_PRED"]) + 0.5
    over, under, _ = dist.probs_from_samples(sims, out["PRA_LINE"].to_numpy()[:, None])
    out["PRA_P_OVER"], out["PRA_P_UNDER"] = over, under
    if player_df is not None:
        order = list(out.columns)
        out = display_season_averages(player_df, out)[order]
    return out, excluded


# ============================================================================= orquestación
def build_inputs(team_df, player_df, games_hist, schedule, start, days, recent_games=5) -> dict:
    as_of = team_df["GAME_DATE"].max()
    upcoming = select_upcoming(schedule, as_of, start, days)
    if upcoming.empty:
        return {"as_of": as_of, "upcoming": upcoming}
    season = upcoming["SEASON"].iloc[0]
    played_sched = schedule[(schedule["SEASON_TYPE"] == "Regular Season") & (schedule["STATUS"] != "scheduled")]
    known = pd.concat([
        team_df[["TEAM_ID", "GAME_DATE"]],
        played_sched[["HOME_TEAM_ID", "GAME_DATE"]].rename(columns={"HOME_TEAM_ID": "TEAM_ID"}),
        played_sched[["AWAY_TEAM_ID", "GAME_DATE"]].rename(columns={"AWAY_TEAM_ID": "TEAM_ID"}),
    ])
    known = known[known["GAME_DATE"] < upcoming["GAME_DATE"].min()]
    long = upcoming_long(upcoming, known)
    fteam = future_team_features(team_snapshot(team_df, season), long)
    gf = future_game_features(games_hist, upcoming, fteam)
    rosters = probable_rosters(player_df, team_df, recent_games)
    pf = future_player_features(player_df, long, rosters, fteam)
    # partidos ya terminados según el calendario que aún no están en los datos procesados
    stale = schedule[(schedule["SEASON_TYPE"] == "Regular Season") & (schedule["STATUS"] == "final")
                     & (~schedule["GAME_ID"].isin(games_hist["GAME_ID"]))]
    return {"as_of": as_of, "upcoming": upcoming, "season": season, "game_features": gf,
            "player_features": pf, "rosters": rosters, "stale_games": int(len(stale))}


LINE_NOTE = ("Línea por defecto = proyección redondeada a X.5 (sin empate). Con líneas enteras el empate existe y "
             "se reporta aparte. No multiplicar probabilidades de varias selecciones: están correlacionadas.")


def generate(team_df, player_df, games_hist, schedule, game_bundle, player_bundle, confidence, start, days,
             recent_games=5, n_sims=10000, generated: datetime | None = None):
    """Predicciones de partidos y jugadores + meta.json. Devuelve (games, players, meta) o None si no hay partidos."""
    inp = build_inputs(team_df, player_df, games_hist, schedule, start, days, recent_games)
    if inp["upcoming"].empty:
        return None, inp
    games = predict_games(game_bundle, inp["game_features"], confidence)
    players, excluded = predict_players(player_bundle, inp["player_features"], n_sims=n_sims, player_df=player_df)
    players = players.merge(games[["GAME_ID", "HOME_ABBR", "AWAY_ABBR"]], on="GAME_ID", how="left")
    generated = generated or datetime.now(timezone.utc)
    meta = {
        "generated_at": generated.isoformat(),
        "season": inp["season"],
        "data_as_of": str(inp["as_of"].date()),
        "window": {"start": str(start.date()), "days": days},
        "n_games": int(len(games)), "n_players": int(len(players)),
        "players_excluded": excluded, "stale_games_missing_in_data": inp["stale_games"],
        "confidence_levels": {"threshold": CONFIDENCE_THRESHOLD, "historical_test": confidence},
        "models": {"games_trained_at": game_bundle["meta"]["trained_at"],
                   "players_trained_at": player_bundle["meta"]["trained_at"],
                   "sklearn": player_bundle["meta"].get("sklearn")},
        "line_note": LINE_NOTE,
        "disclaimer": DISCLAIMER,
    }
    return (games, players, meta), inp


def save_outputs(games: pd.DataFrame, players: pd.DataFrame, meta: dict, root: Path = PRED_DIR) -> Path:
    """Escribe <root>/<fecha local de generación>/ y copia a <root>/latest/."""
    generated = datetime.fromisoformat(meta["generated_at"])
    out_dir = root / generated.astimezone().strftime("%Y-%m-%d")      # fecha local de generación
    out_dir.mkdir(parents=True, exist_ok=True)
    games.to_parquet(out_dir / "games.parquet", index=False)
    players.to_parquet(out_dir / "players.parquet", index=False)
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    shutil.copytree(out_dir, root / "latest", dirs_exist_ok=True)
    return out_dir


def main() -> None:
    from etl.schedule import load_schedule

    parser = argparse.ArgumentParser(description="Predicciones de próximos partidos")
    parser.add_argument("--days", type=int, default=3, help="Horizonte en días (desde --start)")
    parser.add_argument("--start", default=None, help="Fecha inicial YYYY-MM-DD (por defecto hoy)")
    parser.add_argument("--season", default=None, help="Temporada del calendario (por defecto la actual)")
    parser.add_argument("--recent-games", type=int, default=5, help="Ventana para la plantilla probable")
    parser.add_argument("--sims", type=int, default=10000, help="Simulaciones Monte Carlo para PRA")
    parser.add_argument("--upload", action="store_true", help="Sube la carpeta del día a S3 predictions/")
    args = parser.parse_args()

    team_df = pd.read_parquet(PROCESSED_DIR / "team_games.parquet")
    player_df = pd.read_parquet(PROCESSED_DIR / "player_games.parquet")
    games_hist = pd.read_parquet(PROCESSED_DIR / "games.parquet")
    schedule = load_schedule(args.season)
    start = pd.Timestamp(args.start) if args.start else pd.Timestamp.today().normalize()

    game_bundle = joblib.load(SAVED_DIR / "game_model.joblib")
    player_bundle = joblib.load(SAVED_DIR / "player_models.joblib")
    confidence = historical_confidence(pd.read_parquet(SAVED_DIR / "test_predictions_games.parquet"))
    out, inp = generate(team_df, player_df, games_hist, schedule, game_bundle, player_bundle, confidence, start,
                        args.days, args.recent_games, args.sims)
    if out is None:
        raise SystemExit(f"No hay partidos de temporada regular por jugar entre {start.date()} y "
                         f"{(start + pd.Timedelta(days=args.days)).date()} posteriores a los datos "
                         f"({inp['as_of'].date()}).")
    if inp["stale_games"]:
        print(f"AVISO: {inp['stale_games']} partidos ya jugados no están en data/processed (datos hasta "
              f"{inp['as_of'].date()}). Actualiza con: python -m etl.extract --start-year "
              f"{inp['season'][:4]} ; python -m etl.load")
    games, players, meta = out
    out_dir = save_outputs(games, players, meta)
    latest = PRED_DIR / "latest"

    print(f"\nPredicciones generadas {meta['generated_at'][:16].replace('T', ' ')} UTC | temporada "
          f"{meta['season']} | datos hasta {meta['data_as_of']}")
    print(f"{len(games)} partidos, {len(players)} jugadores "
          f"({meta['players_excluded']['no_rotation_or_short_history']} descartados por no ser de rotación o tener "
          "poco historial)")
    show = games.assign(P_LOCAL=games["P_HOME_WIN"].round(3),
                        MARCADOR=games["HOME_PTS_PRED"].map("{:.1f}".format) + "-"
                        + games["AWAY_PTS_PRED"].map("{:.1f}".format))
    print(show[["GAME_DATE", "HOME_ABBR", "AWAY_ABBR", "P_LOCAL", "MARCADOR", "CONFIDENCE"]].to_string(index=False))
    print(f"\n{DISCLAIMER}")
    print(f"Guardado en {out_dir} y {latest}")

    if args.upload:
        from storage.s3_client import upload_dir
        upload_dir(str(out_dir), f"predictions/{out_dir.name}", force=True)
        upload_dir(str(latest), "predictions/latest", force=True)


if __name__ == "__main__":
    main()
