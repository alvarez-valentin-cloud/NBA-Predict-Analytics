"""Análisis de jugadores: proyección de PTS, REB, AST y PRA contra últimos 5, últimos 10 y temporada."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from frontend import api, pickers, ui

STATS = [("PTS", "Puntos"), ("REB", "Rebotes"), ("AST", "Asistencias"), ("PRA", "PTS + REB + AST")]
HIST = [("l5", "Últ. 5"), ("l10", "Últ. 10"), ("season", "Temp.")]


def _comparison(proj: dict) -> go.Figure:
    """Una gráfica por estadística (escalas distintas): promedios previos en gris-azulado y proyección en azul."""
    fig = make_subplots(rows=1, cols=4, subplot_titles=[s[1] for s in STATS], horizontal_spacing=0.06)
    for i, (stat, _) in enumerate(STATS, start=1):
        p = proj[stat]
        ctx = p["context"]
        xs = [lbl for _, lbl in HIST] + ["Modelo"]
        ys = [ctx.get(k) for k, _ in HIST] + [p["mean"]]
        fig.add_bar(x=xs[:-1], y=ys[:-1], name="Promedio previo", legendgroup="hist", showlegend=i == 1,
                    marker=dict(color=ui.NEUTRAL, cornerradius=4), text=[ui.num(v) for v in ys[:-1]],
                    textposition="outside", textfont=dict(color=ui.INK, size=11), cliponaxis=False,
                    hovertemplate="%{x}: %{y:.1f}<extra></extra>", row=1, col=i)
        fig.add_bar(x=xs[-1:], y=ys[-1:], name="Proyección del modelo (barra: rango 10%-90%)", legendgroup="proj",
                    showlegend=i == 1, marker=dict(color=ui.HOME, cornerradius=4),
                    error_y=dict(type="data", symmetric=False, array=[p["q90"] - p["mean"]],
                                 arrayminus=[p["mean"] - p["q10"]], color=ui.INK_2, thickness=1.5, width=6),
                    text=[ui.num(p["mean"])], textposition="inside", insidetextanchor="start",
                    textfont=dict(color="#ffffff", size=11),
                    hovertemplate=f"Proyección %{{y:.1f}} (10%: {p['q10']:.0f}, 90%: {p['q90']:.0f})<extra></extra>",
                    row=1, col=i)
        top = max([v for v in ys if v is not None] + [p["q90"]]) * 1.15
        fig.update_yaxes(range=[0, top], row=1, col=i)
    ui.legend_above_subplots(ui.layout(fig, height=400))
    fig.update_annotations(font=dict(color=ui.INK_2, size=12))
    fig.update_xaxes(showgrid=False, tickfont=dict(size=11), tickangle=0)
    return fig


def _recent(games: list[dict], stat: str, label: str, p: dict) -> go.Figure:
    df = pd.DataFrame(games).head(15).iloc[::-1]
    x = pd.to_datetime(df["game_date"]).dt.strftime("%d/%m") + " " + df["is_home"].map({True: "vs", False: "@"}) \
        + " " + df["opponent"]
    fig = go.Figure()
    fig.add_hrect(y0=p["q10"], y1=p["q90"], fillcolor=ui.HOME, opacity=0.10, line_width=0)
    fig.add_bar(x=x, y=df[stat.lower()], name=f"{label} por partido", marker=dict(color=ui.NEUTRAL, cornerradius=4),
                hovertemplate="%{x}: %{y}<extra></extra>")
    fig.add_hline(y=p["mean"], line=dict(color=ui.HOME, width=2), annotation_position="top left",
                  annotation=dict(text=f"proyección {p['mean']:.1f}", font=dict(color=ui.INK)))
    ui.layout(fig, f"{label}: últimos {len(df)} partidos (franja = rango probable 10%-90% del próximo)", height=330,
              legend=False)
    fig.update_xaxes(tickangle=-45, showgrid=False)
    return fig


def render() -> None:
    ui.setup_page()
    st.title("Análisis de jugadores")
    sel = pickers.player_and_game()
    if sel is None:
        return
    player = sel["player"]
    out = ui.call(api.post, "/predict/player", {"player_id": player["player_id"], **sel["game"]})
    if out is None:
        return

    st.markdown(f"### {out['player_name']} · {sel['label']}")
    st.caption(f"{out['team_abbr']} {'local' if out['is_home'] else 'visitante'} ante {out['opponent_abbr']} · "
               f"minutos: últimos 5 {ui.num(out['minutes_context']['l5'])}, últimos 10 "
               f"{ui.num(out['minutes_context']['l10'])}, temporada {ui.num(out['minutes_context']['season'])} · "
               f"{out['vs_opp_games']} partidos previos contra este rival")
    for w in out["warnings"]:
        if "no jugó" in w:
            st.warning(w)

    proj = out["projections"]
    ui.tiles([(label, ui.num(proj[s]["mean"]),
               f"rango probable {proj[s]['q10']:.0f}-{proj[s]['q90']:.0f} · P(>{proj[s]['line']:g}) "
               f"{ui.pct(proj[s]['p_over'])}") for s, label in STATS])
    st.caption("Rango probable = entre el percentil 10 y el 90 de la distribución predictiva (8 de cada 10 partidos "
               "deberían caer dentro). La línea por defecto es la proyección redondeada a X.5; puedes cambiarla en "
               "la Calculadora.")

    st.subheader("Proyección frente a últimos 5, últimos 10 y temporada")
    ui.show(_comparison(proj), alt="Proyección del modelo frente a promedios previos por estadística")
    with st.expander("Ver tabla"):
        st.dataframe(pd.DataFrame({label: {"Últimos 5": proj[s]["context"]["l5"],
                                           "Últimos 10": proj[s]["context"]["l10"],
                                           "Temporada": proj[s]["context"]["season"],
                                           "Contra este rival": proj[s]["context"]["vs_opp"],
                                           "Misma sede (carrera)": proj[s]["context"]["same_venue"],
                                           "Proyección": proj[s]["mean"], "Percentil 10": proj[s]["q10"],
                                           "Percentil 90": proj[s]["q90"]} for s, label in STATS}).round(1),
                     width="stretch")

    stats = ui.call(api.get, f"/players/{player['player_id']}/stats")
    if stats and stats["games"]:
        stat = st.radio("Estadística", [s for s, _ in STATS], horizontal=True,
                        format_func=lambda s: dict(STATS)[s])
        ui.show(_recent(stats["games"], stat, dict(STATS)[stat], proj[stat]),
                alt=f"{stat} en los últimos partidos con la proyección")
    ui.footer(out["meta"], "No se modelan lesiones ni minutos restringidos.")
