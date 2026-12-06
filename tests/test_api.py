"""
Pruebas de la API (Fase 6) sin PostgreSQL ni modelos reales: SQLite temporal + modelos pequeños entrenados con
los datos sintéticos de tests/test_no_leakage.py. Ejecutar: python -m pytest -q
"""
from datetime import timedelta

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy.exc import OperationalError

from backend.database import loader as L
from backend.database.session import make_engine, session_scope
from backend.deps import get_db
from backend.main import create_app
from backend.services.predictor import Predictor
from models import inference as I
from models.probability import PlattCalibrator, PropDistribution
from tests.test_database import TEAMS, _load_all, _run

SEASON = "2022-23"


@pytest.fixture(scope="module")
def processed():
    from etl.load import run_pipeline
    from tests.test_no_leakage import TODAY, make_raw
    teams, players = make_raw()
    res = run_pipeline(teams, players, today=TODAY)
    res["team_games"]["MIN"] = 240
    return res


def _schedule(processed):
    last = pd.Timestamp(processed["games"]["GAME_DATE"].max())
    rows = [("F1", last + timedelta(days=1), 1, 2), ("F2", last + timedelta(days=2), 3, 4),
            ("F3", last + timedelta(days=3), 2, 1)]
    df = pd.DataFrame(rows, columns=["GAME_ID", "GAME_DATE", "HOME_TEAM_ID", "AWAY_TEAM_ID"])
    abbr = dict(zip(TEAMS["id"], TEAMS["abbreviation"]))
    return df.assign(STATUS="scheduled", SEASON=SEASON, SEASON_TYPE="Regular Season", HOME_PTS=0, AWAY_PTS=0,
                     HOME_ABBR=df["HOME_TEAM_ID"].map(abbr), AWAY_ABBR=df["AWAY_TEAM_ID"].map(abbr),
                     ARENA="Arena", IS_NEUTRAL=False,
                     GAME_TIME_UTC=(df["GAME_DATE"] + pd.Timedelta(hours=24)).dt.tz_localize("UTC"))


def _bundles(processed):
    cat = processed["catalog"]
    gf = processed["game_features"]
    gfeats = cat["game_model"]["features"]
    X = gf[gfeats]
    pipe = lambda est: make_pipeline(SimpleImputer(), StandardScaler(), est)  # noqa: E731
    win = pipe(LogisticRegression(max_iter=500)).fit(X, gf["HOME_WIN"])
    raw = win.predict_proba(X)[:, 1]
    game_bundle = {"win_model": win, "win_source": "classifier", "calibrator": PlattCalibrator().fit(raw, gf["HOME_WIN"]),
                   "margin_model": pipe(Ridge()).fit(X, gf["MARGIN"]),
                   "total_model": pipe(Ridge()).fit(X, gf["TOTAL"]),
                   "margin_sigma": 12.0, "features": gfeats,
                   "meta": {"trained_at": "2022-12-01T00:00:00+00:00", "sklearn": "test"}}
    pf = processed["player_features"]
    pf = pf[pf["PRIOR_GAMES"] >= 5].reset_index(drop=True)
    pfeats = cat["player_model"]["features"]
    models, mu = {}, {}
    for s in ("PTS", "REB", "AST"):
        models[s] = HistGradientBoostingRegressor(max_iter=30, random_state=0).fit(pf[pfeats], pf[f"Y_{s}"])
        mu[s] = np.clip(models[s].predict(pf[pfeats]), 0.05, None)
    y = pd.DataFrame({s: pf[f"Y_{s}"] for s in ("PTS", "REB", "AST")})
    player_bundle = {"models": models, "dist": PropDistribution.fit(pd.DataFrame(mu), y), "features": pfeats,
                     "filters": {"min_prior_games": 5, "rotation_min_l10": 10.0, "season_type": "Regular Season"},
                     "meta": {"trained_at": "2022-12-01T00:00:00+00:00", "sklearn": "test"}}
    return game_bundle, player_bundle


@pytest.fixture(scope="module")
def predictor(processed):
    gb, pb = _bundles(processed)
    conf = {"alta": {"accuracy": 0.79, "n_games": 100}, "media": {"accuracy": 0.6, "n_games": 100}}
    return Predictor(gb, pb, conf, processed["team_games"], processed["player_games"], processed["games"],
                     _schedule(processed))


@pytest.fixture()
def client(tmp_path, processed, predictor):
    engine = make_engine(f"sqlite:///{tmp_path / 'api.db'}")
    L.create_schema(engine)
    _load_all(engine, processed)
    with session_scope(engine) as s:
        L.load_games(s, processed["games"], _schedule(processed))
        L.load_prediction_run(s, *_run(processed, "2022-12-18T20:00:00+00:00", "2022-12-18", ["F1", "F2"], 0.65))

    def db():
        with session_scope(engine) as s:
            yield s

    app = create_app(load_predictor=lambda: predictor)
    app.dependency_overrides[get_db] = db
    with TestClient(app) as c:
        yield c


# --------------------------------------------------------------------------------------------- consultas
def test_health_and_docs(client):
    h = client.get("/health").json()
    assert h["status"] == "ok" and h["database"] and h["predictor"] and h["season"] == SEASON
    paths = client.get("/openapi.json").json()["paths"]
    for p in ["/games", "/teams", "/players", "/players/{player_id}/stats", "/predict/game", "/predict/player",
              "/predict/pra", "/predict/probability", "/predictions/history", "/model/metrics"]:
        assert p in paths
    assert client.get("/docs").status_code == 200


def test_catalog_endpoints(client, processed):
    assert [t["abbreviation"] for t in client.get("/teams").json()] == ["AAA", "BBB", "CCC", "DDD"]
    assert [p["full_name"] for p in client.get("/players", params={"name": "p10"}).json()] == ["P10"]
    st = client.get("/players/101/stats").json()
    pg = processed["player_games"]
    season = pg[pg.PLAYER_ID == 101].sort_values("GAME_DATE")
    season = season[season.SEASON == season.SEASON.iloc[-1]]
    assert st["averages"]["season"]["games"] == len(season)
    assert st["averages"]["season"]["pts"] == pytest.approx(season["PTS"].mean())
    assert st["averages"]["last5"]["pts"] == pytest.approx(season["PTS"].tail(5).mean())
    assert client.get("/players/12345/stats").status_code == 404
    assert client.get("/teams/99/stats").status_code == 404


def test_games_and_saved_predictions(client, processed):
    d0 = (pd.Timestamp(processed["games"]["GAME_DATE"].max()) + timedelta(days=1)).date()
    r = client.get("/games", params={"start": str(d0), "days": 3}).json()
    by = {g["game_id"]: g for g in r["games"]}
    assert set(by) == {"F1", "F2", "F3"} and r["disclaimer"]
    assert by["F1"]["p_home_win"] == pytest.approx(0.65) and by["F3"]["p_home_win"] is None
    pp = client.get("/predictions/players", params={"game_id": "F1", "stat": "PTS"}).json()["predictions"]
    assert len(pp) == 2 and all(p["stat"] == "PTS" for p in pp)
    h = client.get("/predictions/history").json()
    assert h["summary"]["n_games"] == 0 and h["games"] == []


# --------------------------------------------------------------------------------------------- predicción
def test_predict_game_matches_batch_inference(client, processed, predictor):
    """La API y models/inference.py dan exactamente lo mismo para un partido del calendario."""
    r = client.post("/predict/game", json={"game_id": "F1"})
    assert r.status_code == 200
    out = r.json()
    sched = _schedule(processed)
    inp = I.build_inputs(processed["team_games"], processed["player_games"], processed["games"], sched,
                         sched["GAME_DATE"].min(), 1)
    batch = I.predict_games(predictor.game_bundle, inp["game_features"], predictor.confidence).iloc[0]
    assert out["p_home_win"] == pytest.approx(batch["P_HOME_WIN"])
    assert out["margin_pred"] == pytest.approx(batch["MARGIN_PRED"])
    assert out["p_home_win"] + out["p_away_win"] == pytest.approx(1)
    assert out["home_pts_pred"] - out["away_pts_pred"] == pytest.approx(out["margin_pred"])
    assert out["meta"]["disclaimer"] and out["meta"]["data_as_of"] == str(predictor.as_of.date())


def test_predict_game_validations(client, processed):
    last = pd.Timestamp(processed["games"]["GAME_DATE"].max()).date()
    cases = [
        ({"game_id": "NOPE"}, 404),
        ({"home_team_id": 1, "away_team_id": 2, "game_date": str(last)}, 422),        # no es posterior a los datos
        ({"home_team_id": 1, "away_team_id": 1, "game_date": str(last + timedelta(days=5))}, 422),
        ({"home_team_id": 1, "away_team_id": 77, "game_date": str(last + timedelta(days=5))}, 404),
        ({"home_team_id": 1}, 422),
        ({"game_id": "F1", "home_team_id": 1}, 422),
    ]
    for body, code in cases:
        assert client.post("/predict/game", json=body).status_code == code, body
    ok = client.post("/predict/game", json={"home_team_id": 1, "away_team_id": 2,
                                            "game_date": str(last + timedelta(days=5))})
    assert ok.status_code == 200 and ok.json()["game_id"] is None


def test_predict_player_pra_and_probability(client, predictor):
    r = client.post("/predict/player", json={"player_id": 101, "game_id": "F1", "lines": {"PTS": 12}})
    assert r.status_code == 200, r.text
    out = r.json()
    proj = out["projections"]
    assert set(proj) == {"PTS", "REB", "AST", "PRA"} and out["team_abbr"] == "AAA" and out["is_home"]
    for s, p in proj.items():
        assert p["q10"] <= p["q50"] <= p["q90"]
        assert p["p_over"] + p["p_under"] + p["p_push"] == pytest.approx(1, abs=1e-9)
    assert proj["PTS"]["line"] == 12 and proj["PTS"]["p_push"] > 0      # línea entera: empate posible
    assert proj["REB"]["p_push"] == 0                                     # línea X.5
    assert proj["PRA"]["mean"] == pytest.approx(sum(proj[s]["mean"] for s in ("PTS", "REB", "AST")))

    pra = client.post("/predict/pra", json={"player_id": 101, "game_id": "F1", "line": 30.5}).json()
    assert pra["pra"]["mean"] == pytest.approx(proj["PRA"]["mean"]) and pra["pra"]["line"] == 30.5

    # misma probabilidad por /predict/probability y en la proyección
    pr = client.post("/predict/probability", json={"stat": "PTS", "line": 12, "player_id": 101, "game_id": "F1",
                                                   "include_distribution": True}).json()
    assert pr["p_over"] == pytest.approx(proj["PTS"]["p_over"])
    dist = pr["distribution"]
    assert sum(d["prob"] for d in dist) == pytest.approx(1, abs=0.005)
    assert sum(d["prob"] for d in dist if d["value"] > 12) == pytest.approx(pr["p_over"], abs=0.005)

    m = client.post("/predict/probability", json={"stat": "REB", "line": 5.5, "mean": 5.0}).json()
    over, under, _ = predictor.dist.probs("REB", 5.0, 5.5)
    assert m["p_over"] == pytest.approx(float(over[0])) and m["player"] is None


def test_predict_player_errors(client):
    assert client.post("/predict/player", json={"player_id": 999, "game_id": "F1"}).status_code == 404
    r = client.post("/predict/player", json={"player_id": 101, "game_id": "F2"})   # AAA no juega F2
    assert r.status_code == 422 and "no participa" in r.json()["detail"]
    assert client.post("/predict/probability", json={"stat": "PRA", "line": 20, "mean": 20}).status_code == 422
    assert client.post("/predict/probability", json={"stat": "PTS", "line": 20}).status_code == 422


def test_service_unavailable_paths(processed, tmp_path):
    """Sin modelos: los POST responden 503 con el motivo. Sin base: 503 en las consultas."""
    def fail():
        raise FileNotFoundError("Faltan archivos: models/saved/game_model.joblib")

    def db_down():
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))
        yield  # pragma: no cover

    app = create_app(load_predictor=fail)
    app.dependency_overrides[get_db] = db_down
    with TestClient(app) as c:
        r = c.post("/predict/game", json={"game_id": "F1"})
        assert r.status_code == 503 and "game_model.joblib" in r.json()["detail"]
        assert c.get("/teams").status_code == 503
