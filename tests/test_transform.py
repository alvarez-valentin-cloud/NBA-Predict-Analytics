"""
Pruebas de limpieza (sin datos reales). Ejecutar desde la raíz:  python -m pytest -q
"""
import numpy as np

from etl.load import run_pipeline
from tests.test_no_leakage import TODAY, make_raw


def test_games_in_progress_are_dropped_with_their_players():
    """Un partido extraído mientras se juega llega con WL vacío y estadísticas parciales: no debe entrar."""
    teams, players = make_raw()
    last_gid = teams["GAME_ID"].max()
    teams.loc[teams["GAME_ID"] == last_gid, "WL"] = np.nan
    res = run_pipeline(teams, players, today=TODAY)
    assert last_gid not in set(res["games"]["GAME_ID"])
    assert last_gid not in set(res["player_games"]["GAME_ID"])
    assert res["quality_report"]["teams"]["rows_unfinished_games"] == 2


def test_neutral_site_uses_designated_home_from_schedule():
    """Sede neutral: NBA.com escribe '@' para ambos equipos. Sin calendario se descarta; con él, se recupera."""
    teams_raw, players_raw = make_raw()
    gid = teams_raw["GAME_ID"].iloc[0]
    rows = teams_raw["GAME_ID"] == gid
    home_id = int(teams_raw.loc[rows & teams_raw["MATCHUP"].str.contains("vs.", regex=False), "TEAM_ID"].iloc[0])
    teams_raw = teams_raw.copy()
    teams_raw.loc[rows, "MATCHUP"] = teams_raw.loc[rows, "MATCHUP"].str.replace("vs.", "@", regex=False)

    without = run_pipeline(teams_raw, players_raw, today=TODAY)
    assert gid not in set(without["games"]["GAME_ID"])
    assert without["quality_report"]["teams"]["rows_bad_home_away"] == 2

    fixed = run_pipeline(teams_raw, players_raw, today=TODAY, home_map={str(gid): home_id})
    g = fixed["games"].set_index("GAME_ID").loc[gid]
    assert int(g["HOME_TEAM_ID"]) == home_id
    assert fixed["quality_report"]["teams"]["rows_bad_home_away"] == 0
    assert fixed["quality_report"]["teams"]["rows_home_from_schedule"] == 2
