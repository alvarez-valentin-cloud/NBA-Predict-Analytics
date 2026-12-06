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
