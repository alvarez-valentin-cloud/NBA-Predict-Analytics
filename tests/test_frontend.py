"""
Pruebas de humo del dashboard (Fase 7): cada vista corre con streamlit.testing contra la API de prueba
(TestClient de tests/test_api.py, con SQLite y modelos pequeños). Comprueban que no haya excepciones y que se
muestre la advertencia de incertidumbre. Ejecutar: python -m pytest -q
"""
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from frontend import api
from tests.test_api import client, predictor, processed  # noqa: F401  (fixtures)

ROOT = Path(__file__).resolve().parents[1]
VIEWS = ["home", "games", "players", "calculator", "evaluation"]


@pytest.fixture()
def routed(client, monkeypatch):  # noqa: F811
    """El cliente del dashboard habla con el TestClient en vez de la red."""
    def fake(method, path, params=None, body=None):
        resp = client.request(method, path, params=params, json=body)
        if resp.status_code >= 400:
            raise api.ApiError(api._detail(resp), resp.status_code)
        return resp.json()

    monkeypatch.setattr(api, "_request", fake)
    st.cache_data.clear()
    yield
    st.cache_data.clear()


def _app(tmp_path, view: str) -> AppTest:
    script = tmp_path / f"page_{view}.py"
    script.write_text(f"import sys\nsys.path.insert(0, {str(ROOT)!r})\nfrom frontend.views import {view}\n"
                      f"{view}.render()\n", encoding="utf-8")
    return AppTest.from_file(str(script), default_timeout=120)


def _texts(at: AppTest) -> str:
    return " ".join(m.value for m in at.markdown) + " ".join(c.value for c in at.caption)


@pytest.mark.parametrize("view", ["home", "games", "evaluation"])
def test_views_render_without_errors(routed, tmp_path, view):
    at = _app(tmp_path, view).run()
    assert not at.exception, [e.value for e in at.exception]
    assert not at.error, [e.value for e in at.error]


@pytest.mark.parametrize("view", ["players", "calculator"])
def test_player_views_with_hypothetical_game(routed, tmp_path, view):
    at = _app(tmp_path, view).run()
    assert not at.exception
    at.text_input[0].input("p10").run()          # busca el jugador sintético P10 (equipo AAA)
    assert not at.exception, [e.value for e in at.exception]
    # sin partidos reales en los próximos días: se usa el partido hipotético (rival, sede y fecha)
    assert at.selectbox[1].value["game_id"] == "hypothetical"
    assert not at.error and not at.warning, ([e.value for e in at.error], [w.value for w in at.warning])
    assert len(at.get("plotly_chart")) >= 1
    assert "fines educativos" in _texts(at)       # advertencia obligatoria en vistas con predicciones
    if view == "calculator":
        at.number_input[0].set_value(10.0).run()  # línea entera: aparece P(exactamente 10)
        assert not at.exception
        assert "P(exactamente 10)" in _texts(at)
