"""
Pruebas anti-leakage con datos sintéticos (no necesitan internet ni datos reales).
Ejecutar desde la raíz:  python -m pytest -q
"""
import numpy as np
import pandas as pd

from etl.load import run_pipeline

TEAMS = [1, 2, 3, 4]
SEASONS = {"2018-19": "2018-10-20", "2019-20": "2019-10-20", "2020-21": "2020-10-20",
           "2021-22": "2021-10-20", "2022-23": "2022-10-20"}
TODAY = "2023-08-01"


def make_raw(seed: int = 0):
    rng = np.random.default_rng(seed)
    team_rows, player_rows, gid = [], [], 0
    for season, start in SEASONS.items():
        for day in range(0, 60):
            date = pd.Timestamp(start) + pd.Timedelta(days=day)
            order = rng.permutation(TEAMS)
            n_games = rng.integers(1, 3)          # 1 o 2 partidos por noche
            for i in range(n_games):
                home, away = int(order[2 * i]), int(order[2 * i + 1])
                gid += 1
                for team, opp, is_home in [(home, away, True), (away, home, False)]:
                    fga = int(rng.integers(80, 95)); fgm = int(rng.integers(30, 45))
                    fg3a = int(rng.integers(25, 40)); fg3m = int(rng.integers(8, min(15, fgm)))
                    fta = int(rng.integers(15, 30)); ftm = int(rng.integers(10, fta + 1))
                    pts = 2 * fgm + fg3m + ftm
                    abbr = {1: "AAA", 2: "BBB", 3: "CCC", 4: "DDD"}
                    matchup = f"{abbr[team]} vs. {abbr[opp]}" if is_home else f"{abbr[team]} @ {abbr[opp]}"
                    team_rows.append(dict(
                        GAME_ID=f"{gid:08d}", GAME_DATE=date, TEAM_ID=team, TEAM_ABBREVIATION=abbr[team],
                        MATCHUP=matchup, SEASON=season, SEASON_TYPE="Regular Season",
                        FGM=fgm, FGA=fga, FG3M=fg3m, FG3A=fg3a, FTM=ftm, FTA=fta,
                        OREB=int(rng.integers(5, 15)), DREB=int(rng.integers(25, 40)), REB=0,
                        AST=int(rng.integers(15, 32)), STL=int(rng.integers(4, 12)), BLK=int(rng.integers(2, 9)),
                        TOV=int(rng.integers(8, 20)), PF=int(rng.integers(15, 25)), PTS=pts,
                        PLUS_MINUS=0.0, WL="W"))
                    for p in range(5):
                        pfga = int(rng.integers(4, 20)); pfgm = int(rng.integers(1, pfga + 1))
                        pf3a = int(rng.integers(0, pfga + 1)); pf3m = int(rng.integers(0, min(pf3a, pfgm) + 1))
                        pfta = int(rng.integers(0, 8)); pftm = int(rng.integers(0, pfta + 1))
                        player_rows.append(dict(
                            GAME_ID=f"{gid:08d}", GAME_DATE=date, PLAYER_ID=team * 100 + p, PLAYER_NAME=f"P{team}{p}",
                            TEAM_ID=team, TEAM_ABBREVIATION=abbr[team], MATCHUP=matchup, SEASON=season,
                            SEASON_TYPE="Regular Season", MIN=float(rng.integers(18, 38)),
                            FGM=pfgm, FGA=pfga, FG3M=pf3m, FG3A=pf3a, FTM=pftm, FTA=pfta,
                            OREB=int(rng.integers(0, 4)), DREB=int(rng.integers(0, 8)), REB=int(rng.integers(0, 12)),
                            AST=int(rng.integers(0, 10)), STL=int(rng.integers(0, 3)), BLK=int(rng.integers(0, 3)),
                            TOV=int(rng.integers(0, 5)), PF=int(rng.integers(0, 6)),
                            PTS=2 * pfgm + pf3m + pftm, PLUS_MINUS=float(rng.integers(-15, 15))))
    teams = pd.DataFrame(team_rows)
    teams["REB"] = teams["OREB"] + teams["DREB"]
    return teams, pd.DataFrame(player_rows)


def _same(a, b):
    pd.testing.assert_frame_equal(a.reset_index(drop=True), b.reset_index(drop=True), check_dtype=False)


def test_split_is_temporal():
    teams, players = make_raw()
    res = run_pipeline(teams, players, today=TODAY)
    gf = res["game_features"]
    order = {"train": 0, "val": 1, "test": 2}
    last = gf[gf["SPLIT"].isin(order)].groupby("SPLIT")["GAME_DATE"].agg(["min", "max"])
    assert last.loc["train", "max"] < last.loc["val", "min"] < last.loc["test", "min"]
    assert last.loc["val", "max"] < last.loc["test", "min"]


def test_team_features_ignore_current_game():
    """Cambiar el resultado de un partido NO debe alterar sus propias variables,
    pero SÍ las de partidos posteriores."""
    teams, players = make_raw()
    base = run_pipeline(teams, players, today=TODAY)["team_features"]

    team_id = 1
    idx = teams.index[teams["TEAM_ID"] == team_id][40]
    game_id = teams.loc[idx, "GAME_ID"]
    changed_teams = teams.copy()
    changed_teams.loc[idx, "PTS"] = 300
    new = run_pipeline(changed_teams, players, today=TODAY)["team_features"]

    key = (base["TEAM_ID"] == team_id)
    b, n = base[key].reset_index(drop=True), new[key].reset_index(drop=True)
    pos = b.index[b["GAME_ID"] == game_id][0]
    _same(b.iloc[: pos + 1], n.iloc[: pos + 1])          # pasado y presente intactos
    assert not b.iloc[pos + 1:].equals(n.iloc[pos + 1:])  # el futuro sí cambia


def test_player_features_ignore_current_game():
    teams, players = make_raw()
    base = run_pipeline(teams, players, today=TODAY)["player_features"]

    pid = 101
    idx = players.index[players["PLAYER_ID"] == pid][60]
    game_id = players.loc[idx, "GAME_ID"]
    changed = players.copy()
    changed.loc[idx, "PTS"] = 90
    changed.loc[idx, "FGM"] = 40; changed.loc[idx, "FGA"] = 45   # mantener coherencia física
    new = run_pipeline(teams, changed, today=TODAY)["player_features"]

    key = base["PLAYER_ID"] == pid
    b, n = base[key].reset_index(drop=True), new[key].reset_index(drop=True)
    pos = b.index[b["GAME_ID"] == game_id][0]
    feature_cols = [c for c in b.columns if c not in ("Y_PTS", "Y_PRA", "FGA", "IS_OUTLIER")]
    _same(b.iloc[: pos + 1][feature_cols], n.iloc[: pos + 1][feature_cols])
    assert not b.iloc[pos + 1:][feature_cols].equals(n.iloc[pos + 1:][feature_cols])


def test_rolling_matches_manual_calculation():
    teams, players = make_raw()
    res = run_pipeline(teams, players, today=TODAY)
    tf, tg = res["team_features"], res["team_games"]
    one = tg[tg["TEAM_ID"] == 2].reset_index(drop=True)
    feats = tf[tf["TEAM_ID"] == 2].reset_index(drop=True)
    for i in (12, 30, 77):
        manual = one["PTS"].iloc[i - 5: i].mean()          # los 5 partidos ANTERIORES
        assert abs(feats["PTS_L5"].iloc[i] - manual) < 1e-9


def test_no_nulls_in_targets_and_valid_probabilities():
    teams, players = make_raw()
    res = run_pipeline(teams, players, today=TODAY)
    gf, pf = res["game_features"], res["player_features"]
    assert gf[["HOME_WIN", "MARGIN", "TOTAL"]].notna().all().all()
    assert pf[["Y_PTS", "Y_REB", "Y_AST", "Y_PRA"]].notna().all().all()
    assert gf["HOME_H2H_WINRATE"].dropna().between(0, 1).all()
