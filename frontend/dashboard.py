"""
Dashboard de NBA Predict Analytics (Streamlit). Consume la API (FastAPI); no lee la base ni los modelos.

Ejecutar desde la raíz (Windows y Ubuntu), con la API encendida:
    streamlit run frontend/dashboard.py
API en otra dirección:  API_URL=http://127.0.0.1:8000  (PowerShell: $env:API_URL = "http://...")
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # streamlit agrega la carpeta del script, no la raíz del proyecto
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from frontend.views import calculator, evaluation, games, home, players  # noqa: E402

st.set_page_config(page_title="NBA Predict Analytics", page_icon="🏀", layout="wide")

pages = [
    st.Page(home.render, title="Dashboard", icon=":material/scoreboard:", default=True),
    st.Page(games.render, title="Partidos", icon=":material/sports_basketball:", url_path="partidos"),
    st.Page(players.render, title="Jugadores", icon=":material/person:", url_path="jugadores"),
    st.Page(calculator.render, title="Calculadora", icon=":material/calculate:", url_path="calculadora"),
    st.Page(evaluation.render, title="Evaluación del modelo", icon=":material/monitoring:", url_path="evaluacion"),
]

st.navigation(pages, position="sidebar").run()
