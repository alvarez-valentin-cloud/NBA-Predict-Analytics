"""
Prueba de integración del ciclo completo (Fase 8) con datos sintéticos y archivos reales en una carpeta temporal:

  día 1: ETL (corte en una fecha) -> modelos -> models.inference.generate/save_outputs -> cargador de la base
         (desde los archivos, como en la rutina diaria) -> API: el partido guardado coincide con /predict/game
  día 2: llegan los resultados -> ETL y carga incremental -> evaluación live e historial con aciertos correctos

Además: recarga en caliente de la API y la rutina diaria (orden, fallos y reanudación).
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.database import loader as L
from backend.database.session import make_engine, session_scope
from backend.deps import get_db
from backend.main import create_app
from backend.services.predictor import Predictor, PredictorHolder
from etl.load import run_pipeline
from models import inference as I
from scripts import daily
from tests.test_api import _bundles
from tests.test_database import TEAMS
from tests.test_no_leakage import TODAY, make_raw

TRAINED_AT = "2022-12-01T00:00:00+00:00"


def _process(teams_raw, players_raw):
    res = run_pipeline(teams_raw, players_raw, today=TODAY)
    res["team_games"]["MIN"] = 240
    return res


def _write_processed(root: Path, res: dict) -> None:
    proc = root / "data" / "processed"
    proc.mkdir(parents=True, exist_ok=True)
    for name in ("games", "team_games", "player_games"):
        res[name].to_parquet(proc / f"{name}.parquet", index=False)
    TEAMS.to_parquet(proc / "teams.parquet", index=False)


def _schedule(full_games: pd.DataFrame, future_ids: list[str], played: bool) -> pd.DataFrame:
    """Calendario de los partidos 'futuros' (con su resultado solo si ya se jugaron)."""
    g = full_games[full_games["GAME_ID"].isin(future_ids)]
    return pd.DataFrame({
        "GAME_ID": g["GAME_ID"], "GAME_DATE": pd.to_datetime(g["GAME_DATE"]),
        "STATUS": "final" if played else "scheduled", "HOME_TEAM_ID": g["HOME_TEAM_ID"],
        "AWAY_TEAM_ID": g["AWAY_TEAM_ID"], "HOME_ABBR": g["HOME_ABBR"], "AWAY_ABBR": g["AWAY_ABBR"],
        "HOME_PTS": g["HOME_PTS"] if played else 0, "AWAY_PTS": g["AWAY_PTS"] if played else 0,
        "SEASON": g["SEASON"], "SEASON_TYPE": "Regular Season", "ARENA": "Arena", "IS_NEUTRAL": False,
        "GAME_TIME_UTC": (pd.to_datetime(g["GAME_DATE"]) + pd.Timedelta(hours=24)).dt.tz_localize("UTC"),
    })


def _write_models(saved: Path, gb: dict, pb: dict, games_hist: pd.DataFrame) -> None:
    saved.mkdir(parents=True, exist_ok=True)
    joblib.dump(gb, saved / "game_model.joblib")
    joblib.dump(pb, saved / "player_models.joblib")
    for name, sel in [("games", {"win": "logistic_regression"}), ("players", {"PTS": "hgb"})]:
        (saved / f"metrics_{name}.json").write_text(json.dumps(
            {"trained_at": TRAINED_AT, "sklearn": "test", "selected": sel, "test": {"win": {"accuracy": 0.6}}}))


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = tmp_path_factory.mktemp("integracion")
    teams_raw, players_raw = make_raw()
    full = _process(teams_raw, players_raw)
    dates = sorted(pd.to_datetime(full["games"]["GAME_DATE"]).unique())
    cutoff = pd.Timestamp(dates[-3])                      # los últimos 3 días de partidos son "el futuro"
    future = full["games"][pd.to_datetime(full["games"]["GAME_DATE"]) >= cutoff]
    hist = _process(teams_raw[teams_raw["GAME_DATE"] < cutoff], players_raw[players_raw["GAME_DATE"] < cutoff])
    gb, pb = _bundles(hist)
    return {"root": root, "full": full, "hist": hist, "cutoff": cutoff, "future_ids": list(future["GAME_ID"]),
            "gb": gb, "pb": pb}


def test_full_daily_cycle(world, tmp_path):
    root, hist, full, cutoff = world["root"], world["hist"], world["full"], world["cutoff"]
    data, saved = root / "data", root / "models" / "saved"
    engine = make_engine(f"sqlite:///{tmp_path / 'ciclo.db'}")
    L.create_schema(engine)

    # ---------------------------------------------------------------- día 1: datos hasta el corte, predicciones
    _write_processed(root, hist)
    sched_dir = data / "raw" / "schedule"
    sched_dir.mkdir(parents=True, exist_ok=True)
    sched = _schedule(full["games"], world["future_ids"], played=False)
    sched.to_parquet(sched_dir / "schedule_2022-23.parquet", index=False)
    _write_models(saved, world["gb"], world["pb"], hist["games"])
    conf = {"alta": {"accuracy": 0.79, "n_games": 10}, "media": {"accuracy": 0.6, "n_games": 10}}
    out, inp = I.generate(hist["team_games"], hist["player_games"], hist["games"], sched, world["gb"], world["pb"],
                          conf, cutoff, days=3, n_sims=500,
                          generated=datetime(2022, 12, 15, 12, tzinfo=timezone.utc))
    assert out is not None and inp["stale_games"] == 0
    games, players, meta = out
    assert set(games["GAME_ID"]) == set(world["future_ids"])
    assert meta["data_as_of"] < str(cutoff.date()) and meta["disclaimer"]
    I.save_outputs(games, players, meta, data / "predictions")
    assert (data / "predictions" / "latest" / "meta.json").exists()

    res1 = L.run(engine, full=True, data=data, saved=saved)
    assert res1["predictions"] == 1 and res1["evaluations"] == 0       # todavía no hay resultados

    predictor = Predictor(world["gb"], world["pb"], conf, hist["team_games"], hist["player_games"], hist["games"],
                          sched)

    def db():
        with session_scope(engine) as s:
            yield s

    app = create_app(load_predictor=lambda: predictor)
    app.dependency_overrides[get_db] = db
    with TestClient(app) as c:
        stored = {g["game_id"]: g for g in c.get("/games", params={"start": str(cutoff.date()), "days": 3})
                  .json()["games"]}
        assert set(stored) == set(world["future_ids"])
        gid = world["future_ids"][0]
        live = c.post("/predict/game", json={"game_id": gid}).json()
        # lote guardado en la base == predicción a pedido de la API (mismas funciones, mismos datos)
        assert stored[gid]["p_home_win"] == pytest.approx(live["p_home_win"])
        assert stored[gid]["margin_pred"] == pytest.approx(live["margin_pred"])
        pp = c.get("/predictions/players", params={"game_id": gid}).json()["predictions"]
        assert len(pp) == 4 * len(players[players["GAME_ID"] == gid])

        # ---------------------------------------------------------- día 2: llegan los resultados
        _write_processed(root, full)
        _schedule(full["games"], world["future_ids"], played=True).to_parquet(
            sched_dir / "schedule_2022-23.parquet", index=False)
        res2 = L.run(engine, full=False, data=data, saved=saved)       # incremental, como la rutina diaria
        assert res2["evaluations"] > 0

        hist_resp = c.get("/predictions/history").json()
        truth = full["games"].set_index("GAME_ID")
        rows = hist_resp["games"]
        assert {r["game_id"] for r in rows} == set(world["future_ids"])
        for r in rows:
            assert r["correct"] == ((r["p_home_win"] >= 0.5) == bool(truth.loc[r["game_id"], "HOME_WIN"]))
            assert r["home_pts"] == truth.loc[r["game_id"], "HOME_PTS"]
        acc = np.mean([r["correct"] for r in rows])
        assert hist_resp["summary"]["accuracy"] == pytest.approx(acc)

        live_metrics = {(m["target"], m["metric"]): m for m in
                        c.get("/model/metrics", params={"name": "games", "split": "live"}).json()["metrics"]}
        assert live_metrics[("win", "accuracy")]["value"] == pytest.approx(acc)
        assert live_metrics[("win", "accuracy")]["n"] == len(rows)
        pm = c.get("/model/metrics", params={"name": "players", "split": "live"}).json()["metrics"]
        assert {m["target"] for m in pm} == {"PTS", "REB", "AST", "PRA"}

        # los partidos ya jugados no aparecen como próximos
        assert c.get("/games", params={"start": str(cutoff.date()), "days": 3}).json()["games"] == []


def test_predictor_hot_reload():
    state = {"version": 1, "loads": 0}

    def load():
        state["loads"] += 1
        if state["version"] == 99:
            raise FileNotFoundError("archivo dañado")
        return FakePredictor(f"predictor-v{state['version']}")

    class FakePredictor(str):
        def info(self):
            return {}

    h = PredictorHolder(load, fingerprint=lambda: state["version"], check_every=0)
    assert h.get() == "predictor-v1" and state["loads"] == 1
    assert h.get() == "predictor-v1" and state["loads"] == 1          # sin cambios: no recarga
    state["version"] = 2
    assert h.get() == "predictor-v2" and h.error is None
    state["version"] = 99                                              # falla la recarga: se conserva la anterior
    assert h.get() == "predictor-v2" and "dañado" in h.error


def test_create_app_watches_disk_only_for_default_loader(monkeypatch):
    """Regresión: la comparación con Predictor.from_disk debe ser == (con 'is' nunca recargaba)."""
    seen = {}

    class FakeHolder:
        def __init__(self, load, fingerprint=None, check_every=30):
            seen["fingerprint"] = fingerprint
            self.error = None

        def get(self):
            return None

    import backend.main as M
    monkeypatch.setattr(M, "PredictorHolder", FakeHolder)
    with TestClient(M.create_app()):
        assert seen["fingerprint"] is M.disk_fingerprint
    with TestClient(M.create_app(load_predictor=lambda: None)):
        assert seen["fingerprint"] is None


def test_daily_routine_order_failure_and_resume(monkeypatch, capsys):
    calls = []

    def fake_call(cmd):
        calls.append(cmd[2])                       # módulo: etl.extract, etl.load, ...
        return 1 if cmd[2] == "models.inference" else 0

    monkeypatch.setattr(daily.subprocess, "call", fake_call)
    code = daily.main([])
    assert code == 1
    assert calls == ["etl.extract", "etl.load", "etl.schedule", "models.inference"]   # se detiene al fallar
    out = capsys.readouterr().out
    assert "--only predict,database" in out                                            # cómo reanudar

    calls.clear()
    assert daily.main(["--skip", "extract,predict"]) == 0
    assert calls == ["etl.load", "etl.schedule", "backend.database.loader"]
    calls.clear()
    assert daily.main(["--upload", "--only", "upload"]) == 0
    assert calls == ["storage.s3_client"] * 3
    with pytest.raises(SystemExit):
        daily.main(["--only", "upload"])                                               # upload exige --upload
    assert daily.season_start_year(datetime(2026, 12, 6).date()) == 2026
    assert daily.season_start_year(datetime(2027, 3, 1).date()) == 2026
    assert daily.season_start_year(datetime(2027, 10, 20).date()) == 2027
