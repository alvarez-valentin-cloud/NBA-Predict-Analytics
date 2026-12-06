"""
Pruebas del módulo de inferencia con datos sintéticos (sin internet ni datos reales).
La prueba central: las variables que construye la inferencia para un partido "futuro" deben ser
IDÉNTICAS a las que el ETL calcula para ese mismo partido en el entrenamiento.
Ejecutar desde la raíz:  python -m pytest -q
"""
import numpy as np
import pandas as pd

from etl.load import run_pipeline
from models import inference as I
from tests.test_no_leakage import TODAY, make_raw

CUTOFF = pd.Timestamp("2022-11-20")       # mitad de la última temporada sintética (2022-23)


def _setup(days=1):
    teams, players = make_raw()
    full = run_pipeline(teams, players, today=TODAY)
    hist = run_pipeline(teams[teams["GAME_DATE"] < CUTOFF], players[players["GAME_DATE"] < CUTOFF], today=TODAY)
    g = full["games"]
    schedule = g.assign(STATUS=np.where(g["GAME_DATE"] < CUTOFF, "final", "scheduled"))[
        ["GAME_ID", "GAME_DATE", "SEASON", "SEASON_TYPE", "STATUS", "HOME_TEAM_ID", "AWAY_TEAM_ID",
         "HOME_ABBR", "AWAY_ABBR"]]
    inp = I.build_inputs(hist["team_games"], hist["player_games"], hist["games"], schedule, CUTOFF, days)
    return full, hist, inp


def test_game_features_match_training_features():
    full, _, inp = _setup(days=1)
    feats = full["catalog"]["game_model"]["features"]
    assert not inp["upcoming"].empty
    got = inp["game_features"].set_index("GAME_ID").sort_index()
    exp = full["game_features"].set_index("GAME_ID").loc[got.index].sort_index()
    pd.testing.assert_frame_equal(got[feats], exp[feats], check_dtype=False)


def test_player_features_match_training_features():
    full, _, inp = _setup(days=1)
    feats = full["catalog"]["player_model"]["features"]
    got = inp["player_features"].set_index(["GAME_ID", "PLAYER_ID"]).sort_index()
    exp = full["player_features"].set_index(["GAME_ID", "PLAYER_ID"])
    assert set(got.index) == set(exp.loc[exp.index.get_level_values(0).isin(inp["upcoming"]["GAME_ID"])].index)
    pd.testing.assert_frame_equal(got[feats], exp.loc[got.index, feats], check_dtype=False)


def test_multi_day_horizon_uses_schedule_rest_and_only_past_data():
    full, hist, inp = _setup(days=6)
    gf, pf = inp["game_features"], inp["player_features"]
    assert gf["GAME_DATE"].min() >= CUTOFF and len(gf) == len(inp["upcoming"])
    assert pf["SLOT"].max() > 1                                         # hay equipos con varios partidos
    # el descanso sale del calendario y coincide con el del ETL completo
    team_full = full["team_games"].set_index(["GAME_ID", "TEAM_ID"])["DAYS_SINCE_LAST"]
    for side in ("HOME", "AWAY"):
        keys = list(zip(gf["GAME_ID"], gf[f"{side}_TEAM_ID"]))
        assert np.array_equal(gf[f"{side}_DAYS_SINCE_LAST"].to_numpy(), team_full.loc[keys].to_numpy())
    # sin leakage: medias móviles idénticas para todos los partidos del horizonte de un mismo equipo
    s = pf.groupby("PLAYER_ID")["PTS_L10"].nunique()
    assert (s == 1).all()
    assert np.allclose(pf.groupby("PLAYER_ID")["PRIOR_GAMES"].diff().dropna(), 1)


def test_future_results_do_not_change_inference_features():
    _, _, inp = _setup(days=3)
    teams, players = make_raw()
    teams2, players2 = teams.copy(), players.copy()
    later = players2["GAME_DATE"] >= CUTOFF
    players2.loc[later, "PTS"] = players2.loc[later, "PTS"] + 50       # resultados "futuros" alterados
    hist = run_pipeline(teams2[teams2["GAME_DATE"] < CUTOFF], players2[~later], today=TODAY)
    assert hist["player_games"]["GAME_DATE"].max() < CUTOFF
    # la inferencia solo recibe el historial: cambiar el futuro no puede alterar nada
    pd.testing.assert_frame_equal(
        inp["player_features"].reset_index(drop=True),
        I.build_inputs(hist["team_games"], hist["player_games"], hist["games"],
                       _setup(days=3)[2]["upcoming"].assign(STATUS="scheduled"), CUTOFF, 3)[
            "player_features"].reset_index(drop=True), check_dtype=False)


def test_probable_roster_uses_current_team_and_recent_games():
    team_df = pd.DataFrame({"GAME_ID": ["g1", "g2", "g3", "g4"], "TEAM_ID": [1, 1, 2, 2],
                            "GAME_DATE": pd.to_datetime(["2026-11-01", "2026-11-03", "2026-11-01", "2026-11-03"])})
    player_df = pd.DataFrame({
        "PLAYER_ID": [10, 11, 11, 12],
        "PLAYER_NAME": ["activo", "traspasado", "traspasado", "lesionado"],
        "TEAM_ID": [1, 1, 2, 1],
        "GAME_ID": ["g2", "g1", "g4", "g1"],
        "GAME_DATE": pd.to_datetime(["2026-11-03", "2026-11-01", "2026-11-03", "2026-11-01"])})
    r = I.probable_rosters(player_df, team_df, recent_games=1).set_index("PLAYER_ID")["TEAM_ID"]
    assert r.to_dict() == {10: 1, 11: 2}                              # el lesionado (sin jugar) queda fuera


def test_confidence_levels_come_from_test_history():
    t = pd.DataFrame({"P_HOME": [0.9, 0.2, 0.6, 0.45], "HOME_WIN": [1, 1, 1, 0]})
    c = I.historical_confidence(t)
    assert c["alta"] == {"accuracy": 0.5, "n_games": 2} and c["media"] == {"accuracy": 1.0, "n_games": 2}
