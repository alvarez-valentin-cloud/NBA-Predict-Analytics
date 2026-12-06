"""Selector de jugador y partido (compartido por Jugadores y Calculadora; la selección se conserva entre páginas)."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from frontend import api, ui

HYPOTHETICAL = "hypothetical"


def _remember(key: str, value) -> None:
    st.session_state[f"_keep_{key}"] = value


def _recall(key: str, default=None):
    return st.session_state.get(f"_keep_{key}", default)


def player_and_game() -> dict | None:
    """Devuelve {'player': {...}, 'game': {...campos para /predict/...}, 'label': str} o None."""
    health = ui.call(api.get, "/health")
    season = health.get("season") if health else None

    c1, c2 = st.columns([1, 2])
    query = c1.text_input("Buscar jugador", value=_recall("query", ""), placeholder="p. ej. jokic, doncic, tatum")
    _remember("query", query)
    if len(query.strip()) < 2:
        st.info("Escribe al menos 2 letras del nombre (sin importar acentos).")
        return None
    players = ui.call(api.get, "/players", name=query.strip(), season=season, limit=50)
    if not players:
        if players is not None:
            st.warning(f"No hay jugadores con '{query}' en la temporada {season}.")
        return None
    ids = [p["player_id"] for p in players]
    prev = _recall("player_id")
    player = c2.selectbox("Jugador", players, index=ids.index(prev) if prev in ids else 0,
                          format_func=lambda p: f"{p['full_name']} ({p['abbreviation']}, {p['games']} partidos)")
    _remember("player_id", player["player_id"])

    team_id = player["team_id"]
    data = ui.call(api.get, "/games", start=str(date.today()), days=7)
    upcoming = [g for g in (data or {}).get("games", []) if team_id in (g["home_team_id"], g["away_team_id"])
                and g["status"] == "scheduled"]
    options = upcoming + [{"game_id": HYPOTHETICAL}]

    def label(g):
        if g["game_id"] == HYPOTHETICAL:
            return "Partido hipotético (elige rival, sede y fecha)…"
        return f"{pd.Timestamp(g['game_date']):%d/%m} · {g['away_abbr']} @ {g['home_abbr']}"

    game = st.selectbox("Partido", options, format_func=label)
    if game["game_id"] != HYPOTHETICAL:
        return {"player": player, "game": {"game_id": game["game_id"]}, "label": label(game)}

    teams = ui.call(api.get, "/teams") or []
    rivals = [t for t in teams if t["team_id"] != team_id]
    c1, c2, c3 = st.columns(3)
    opp = c1.selectbox("Rival", rivals, format_func=lambda t: f"{t['abbreviation']} · {t['full_name']}")
    is_home = c2.radio("Sede", ["Local", "Visitante"], horizontal=True) == "Local"
    gdate = c3.date_input("Fecha", value=date.today() + timedelta(days=1), format="DD/MM/YYYY")
    if not opp:
        return None
    where = "vs" if is_home else "@"
    return {"player": player,
            "game": {"opponent_team_id": opp["team_id"], "is_home": is_home, "game_date": str(gdate)},
            "label": f"{gdate:%d/%m} · {player['abbreviation']} {where} {opp['abbreviation']} (hipotético)"}
