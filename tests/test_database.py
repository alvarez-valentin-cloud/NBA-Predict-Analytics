"""
Pruebas de la capa de datos (Fase 5) con SQLite en un archivo temporal: no necesitan PostgreSQL.
El mismo código corre contra PostgreSQL (verificado a mano con docker compose). Ejecutar: python -m pytest -q
"""
from datetime import timedelta

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from backend.database import loader as L
from backend.database import queries as Q
from backend.database.models import (Evaluation, Game, PlayerGameStats, PlayerPrediction, TeamGameStats,
                                     normalize_name)
from backend.database.session import make_engine, session_scope
from etl.load import run_pipeline
from tests.test_no_leakage import TODAY, make_raw

TEAMS = pd.DataFrame({"id": [1, 2, 3, 4], "full_name": ["Alpha A", "Beta B", "Gamma C", "Delta D"],
                      "abbreviation": ["AAA", "BBB", "CCC", "DDD"], "nickname": ["A", "B", "C", "D"],
                      "city": ["a", "b", "c", "d"], "state": [None] * 4, "year_founded": [1990] * 4})
DISCLAIMER = "Proyecciones con fines educativos; no son certezas."


@pytest.fixture(scope="module")
def processed():
    teams, players = make_raw()
    res = run_pipeline(teams, players, today=TODAY)
    res["team_games"]["MIN"] = 240  # los logs reales de NBA.com traen MIN; los sintéticos no
    return res


def _schedule(processed):
    """Calendario: un partido ya jugado (aporta sede), dos futuros, uno de pretemporada y uno con equipo ajeno."""
    games = processed["games"]
    last = games.sort_values("GAME_DATE").iloc[-1]
    d0 = pd.Timestamp(last["GAME_DATE"]) + pd.Timedelta(days=1)
    rows = [
        (last["GAME_ID"], last["GAME_DATE"], "final", last["HOME_TEAM_ID"], last["AWAY_TEAM_ID"], 100, 90,
         "Arena Uno", "Regular Season"),
        ("F1", d0, "scheduled", 1, 2, 0, 0, "Arena Dos", "Regular Season"),
        ("F2", d0 + pd.Timedelta(days=1), "scheduled", 3, 4, 0, 0, "Arena Tres", "Regular Season"),
        ("PRE", d0, "final", 1, 3, 120, 110, "Arena Pre", "Pre Season"),
        ("FOREIGN", d0, "scheduled", 1, 99, 0, 0, "Fuera", "Regular Season"),
    ]
    df = pd.DataFrame(rows, columns=["GAME_ID", "GAME_DATE", "STATUS", "HOME_TEAM_ID", "AWAY_TEAM_ID", "HOME_PTS",
                                     "AWAY_PTS", "ARENA", "SEASON_TYPE"])
    df["GAME_DATE"] = pd.to_datetime(df["GAME_DATE"])
    df["GAME_TIME_UTC"] = (df["GAME_DATE"] + pd.Timedelta(hours=24)).dt.tz_localize("UTC")
    df["IS_NEUTRAL"] = False
    df["SEASON"] = "2022-23"
    return df


def _load_all(engine, processed, player_games=None):
    with session_scope(engine) as s:
        L.load_teams(s, TEAMS)
        L.load_players(s, processed["player_games"])
        L.load_games(s, processed["games"], _schedule(processed))
        L.load_team_stats(s, processed["team_games"], full=True)
        L.load_player_stats(s, processed["player_games"] if player_games is None else player_games, full=True)


@pytest.fixture()
def engine(tmp_path, processed):
    eng = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    L.create_schema(eng)
    _load_all(eng, processed)
    return eng


def _run(processed, generated_at, data_as_of, games_rows, p_home=0.7):
    """Una corrida de predicción con el mismo formato que models.inference."""
    meta = {"generated_at": generated_at, "season": "2022-23", "data_as_of": data_as_of,
            "window": {"start": data_as_of, "days": 3},
            "models": {"games_trained_at": "2022-12-01T00:00:00+00:00",
                       "players_trained_at": "2022-12-01T00:00:00+00:00", "sklearn": "x"},
            "disclaimer": DISCLAIMER}
    g = pd.DataFrame([{"GAME_ID": gid, "P_HOME_WIN": p_home, "CONFIDENCE": "alta" if p_home >= .7 else "media",
                       "CONFIDENCE_HIST_ACCURACY": 0.79, "MARGIN_PRED": 6.0, "TOTAL_PRED": 220.0,
                       "HOME_DAYS_REST": 1, "AWAY_DAYS_REST": 2} for gid in games_rows])
    pg = processed["player_games"]
    rows = []
    for gid in games_rows:
        for pid in [101, 201]:
            r = {"GAME_ID": gid, "GAME_DATE": pd.Timestamp("2022-12-19"), "PLAYER_ID": pid,
                 "PLAYER_NAME": pg.loc[pg.PLAYER_ID == pid, "PLAYER_NAME"].iloc[0], "TEAM_ID": pid // 100}
            for stat, mu in {"PTS": 15.0, "REB": 5.0, "AST": 4.0, "PRA": 24.0}.items():
                r.update({f"{stat}_PRED": mu, f"{stat}_Q10": mu - 6, f"{stat}_Q50": mu, f"{stat}_Q90": mu + 6,
                          f"{stat}_LINE": np.floor(mu) + 0.5, f"{stat}_P_OVER": 0.45, f"{stat}_P_UNDER": 0.55})
            rows.append(r)
    return meta, g, pd.DataFrame(rows)


def _count(engine, model):
    with session_scope(engine) as s:
        return s.execute(select(func.count()).select_from(model)).scalar()


# --------------------------------------------------------------------------------------------- carga
def test_load_matches_source_and_is_idempotent(engine, processed):
    _load_all(engine, processed)  # segunda vez: no duplica
    pg = processed["player_games"]
    assert _count(engine, PlayerGameStats) == len(pg)
    assert _count(engine, TeamGameStats) == len(processed["team_games"])
    assert _count(engine, Game) == len(processed["games"]) + 2  # + F1 y F2 (sin pretemporada ni equipo ajeno)
    with session_scope(engine) as s:
        pts, pra = s.execute(select(func.sum(PlayerGameStats.pts), func.sum(PlayerGameStats.pra))).one()
    assert pts == pg["PTS"].sum() and pra == (pg["PTS"] + pg["REB"] + pg["AST"]).sum()


def test_schedule_merge(engine, processed):
    last_id = _schedule(processed)["GAME_ID"].iloc[0]
    src = processed["games"].set_index("GAME_ID").loc[last_id]
    with session_scope(engine) as s:
        played = s.get(Game, last_id)
        future = s.get(Game, "F1")
        assert s.get(Game, "PRE") is None and s.get(Game, "FOREIGN") is None
        # el resultado manda desde data/processed; el calendario solo aporta sede y hora
        assert (played.status, played.home_pts, played.arena) == ("final", src["HOME_PTS"], "Arena Uno")
        assert (future.status, future.home_pts, future.away_pts) == ("scheduled", None, None)


def test_foreign_keys_are_enforced(engine):
    with pytest.raises(IntegrityError):
        with session_scope(engine) as s:
            s.add(PlayerGameStats(game_id="NO_EXISTE", player_id=101, team_id=1, minutes=10, is_outlier=False))


def test_incremental_load_only_touches_recent_games(engine, processed):
    pg = processed["player_games"].copy()
    recent, old = pg["GAME_DATE"].idxmax(), pg["GAME_DATE"].idxmin()
    pg.loc[[recent, old], "PTS"] = 99
    keys = [(pg.loc[i, "GAME_ID"], int(pg.loc[i, "PLAYER_ID"])) for i in (recent, old)]

    def pts():
        with session_scope(engine) as s:
            return [s.get(PlayerGameStats, k).pts for k in keys]

    with session_scope(engine) as s:
        n = L.load_player_stats(s, pg, full=False)
    assert n < len(pg) and pts() == [99, processed["player_games"].loc[old, "PTS"]]
    with session_scope(engine) as s:
        L.load_player_stats(s, pg, full=True)
    assert pts() == [99, 99]


# --------------------------------------------------------------------------------------------- consultas
def test_search_is_accent_insensitive(engine):
    assert normalize_name("Nikola  Jokić") == "nikola jokic"
    with session_scope(engine) as s:
        hit = Q.search_players(s, "p10")
        assert [r["full_name"] for r in hit] == ["P10"] and hit[0]["abbreviation"] == "AAA"
        assert Q.search_players(s, "%") == []  # comodines escapados


def test_upcoming_games_use_latest_run_and_derive_fields(engine, processed):
    d0 = _schedule(processed)["GAME_DATE"].iloc[1].date()
    with session_scope(engine) as s:
        L.load_prediction_run(s, *_run(processed, "2022-12-18T10:00:00+00:00", "2022-12-18", ["F1", "F2"], 0.30))
        L.load_prediction_run(s, *_run(processed, "2022-12-18T20:00:00+00:00", "2022-12-18", ["F1"], 0.65))
        up = {r["game_id"]: r for r in Q.upcoming_games(s, d0, days=3)}
        assert set(up) == {"F1", "F2"}
        f1, f2 = up["F1"], up["F2"]
        assert f1["p_home_win"] == pytest.approx(0.65) and f1["favorite"] == "AAA"   # corrida más reciente
        assert f2["p_home_win"] == pytest.approx(0.30) and f2["favorite"] == "DDD"   # solo la primera la tenía
        assert f1["p_away_win"] == pytest.approx(0.35)
        assert (f1["home_pts_pred"], f1["away_pts_pred"]) == (113.0, 107.0)
        assert f1["disclaimer"] == DISCLAIMER
        pp = Q.latest_player_predictions(s, game_id="F1")
        assert len(pp) == 2 * 4 and {r["stat"] for r in pp} == {"PTS", "REB", "AST", "PRA"}
        assert len(Q.latest_player_predictions(s, player_id=101, stat="pts")) == 2  # F1 y F2


def test_player_game_log_derives_opponent_and_venue(engine, processed):
    pg = processed["player_games"]
    row = pg[pg.PLAYER_ID == 101].sort_values("GAME_DATE").iloc[-1]
    with session_scope(engine) as s:
        log = Q.player_game_log(s, 101, last_n=1)[0]
        tlog = Q.team_game_log(s, 1, last_n=1)[0]
    abbr = {1: "AAA", 2: "BBB", 3: "CCC", 4: "DDD"}
    assert log["game_id"] == row["GAME_ID"] and log["pts"] == row["PTS"]
    assert log["is_home"] == bool(row["IS_HOME"]) and log["opponent"] == abbr[row["OPP_TEAM_ID"]]
    assert tlog["opp_pts"] is not None and tlog["opponent"] != "AAA"


# --------------------------------------------------------------------------------------------- evaluación
def test_live_evaluation_and_history_ignore_runs_with_future_data(engine, processed):
    games = processed["games"].sort_values("GAME_DATE")
    last2 = games.tail(2)
    first, last = pd.Timestamp(last2["GAME_DATE"].min()), pd.Timestamp(last2["GAME_DATE"].max())
    before, same = (first - timedelta(days=1)).date().isoformat(), last.date().isoformat()
    with session_scope(engine) as s:
        L.load_prediction_run(s, *_run(processed, f"{before}T12:00:00+00:00", before, list(last2["GAME_ID"]), 0.7))
        # corrida con datos del mismo día del partido (podría conocer el resultado): no debe contar
        L.load_prediction_run(s, *_run(processed, f"{same}T23:00:00+00:00", same, list(last2["GAME_ID"]), 0.2))
        L.evaluate_live(s)
        ev = {(r.target, r.metric): r for r in s.execute(select(Evaluation).where(Evaluation.split == "live"))
              .scalars()}
        hist = Q.prediction_history(s)

    valid = last2[pd.to_datetime(last2["GAME_DATE"]) > pd.Timestamp(before)]
    y = valid["HOME_WIN"].to_numpy(float)
    assert ev[("win", "accuracy")].n == len(valid)
    assert ev[("win", "accuracy")].value == pytest.approx(np.mean(y == 1))
    assert ev[("win", "brier")].value == pytest.approx(np.mean((0.7 - y) ** 2))
    assert {r["game_id"] for r in hist} == set(valid["GAME_ID"])
    assert all(r["p_home_win"] == pytest.approx(0.7) for r in hist)
    assert all(r["correct"] == bool(w) for r, w in zip(sorted(hist, key=lambda r: r["game_id"]),
                                                        valid.sort_values("GAME_ID")["HOME_WIN"]))
    # jugadores: MAE contra lo real (101 y 201 jugaron esos partidos)
    pg = processed["player_games"].merge(valid[["GAME_ID"]])
    pts = pg[pg.PLAYER_ID.isin([101, 201])]["PTS"].to_numpy(float)
    assert ev[("PTS", "mae")].value == pytest.approx(np.mean(np.abs(pts - 15.0)))
    assert ev[("PTS", "did_not_play_rate")].value == pytest.approx(1 - len(pts) / (2 * len(valid)))


def test_metric_rows_flatten_training_json():
    metrics = {"trained_at": "x", "selected": {"win": "lr"},
               "selection_validation": {"win": {"lr": {"accuracy": 0.6}}},
               "test": {"win_calibrated": {"brier": 0.2, "table": [1, 2]}, "n_games": 10},
               "test_regression": {"PTS": {"r2": 0.49}}, "naive_test": {"PTS": {"mae": 5.0}},
               "dispersion_final": {"PTS": {"alpha": 0.1}}}
    rows = {(r["split"], r["target"], r["metric"]): r["value"] for r in L._metric_rows(metrics, 1, None)}
    assert rows == {("validation", "win", "selection.lr.accuracy"): 0.6, ("test", "win_calibrated", "brier"): 0.2,
                    ("test", "_all", "n_games"): 10.0, ("test", "PTS", "regression.r2"): 0.49,
                    ("test", "PTS", "naive.mae"): 5.0}
