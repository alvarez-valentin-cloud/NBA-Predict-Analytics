"""Calculadora de probabilidades: línea personalizada, P(superar), P(por debajo) y distribución de resultados."""
from __future__ import annotations

import math

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from frontend import api, pickers, ui

STATS = {"PTS": "Puntos", "REB": "Rebotes", "AST": "Asistencias", "PRA": "PTS + REB + AST"}


def _histogram(dist: list[dict], line: float, label: str) -> go.Figure:
    df = pd.DataFrame(dist)
    zone = pd.Series("Por debajo", index=df.index)
    zone[df["value"] > line] = "Supera la línea"
    zone[df["value"] == line] = "Igual a la línea"
    colors = {"Supera la línea": ui.HOME, "Por debajo": ui.AWAY, "Igual a la línea": ui.NEUTRAL}
    fig = go.Figure()
    for name in ["Por debajo", "Igual a la línea", "Supera la línea"]:
        part = df[zone == name]
        if part.empty:
            continue
        fig.add_bar(x=part["value"], y=part["prob"], name=name, marker=dict(color=colors[name], cornerradius=3),
                    hovertemplate=f"{label} = %{{x}}: %{{y:.1%}}<extra>{name}</extra>")
    fig.add_vline(x=line, line=dict(color=ui.INK, width=2),
                  annotation=dict(text=f"línea {line:g}", font=dict(color=ui.INK), yanchor="bottom"))
    ui.layout(fig, f"Distribución de {label.lower()} posibles", height=380)
    fig.update_layout(bargap=0.12)
    fig.update_yaxes(tickformat=".0%", title="Probabilidad")
    fig.update_xaxes(title=label, showgrid=False)
    return fig


def render() -> None:
    ui.setup_page()
    st.title("Calculadora de probabilidades")
    sel = pickers.player_and_game()
    if sel is None:
        return
    pid = sel["player"]["player_id"]
    base = ui.call(api.post, "/predict/player", {"player_id": pid, **sel["game"]})
    if base is None:
        return

    c1, c2 = st.columns([2, 1])
    stat = c1.radio("Estadística", list(STATS), horizontal=True, format_func=lambda s: STATS[s])
    mean = base["projections"][stat]["mean"]
    default = math.floor(mean) + 0.5
    line = c2.number_input("Línea", min_value=0.0, max_value=150.0, value=float(default), step=0.5,
                           key=f"line_{pid}_{stat}",
                           help="Con X.5 no hay empate posible; con un número entero sí (se muestra aparte).")

    res = ui.call(api.post, "/predict/probability", {"stat": stat, "line": line, "player_id": pid,
                                                     "include_distribution": True, **sel["game"]})
    if res is None:
        return
    st.markdown(f"### {base['player_name']} · {sel['label']}")
    items = [("Proyección", ui.num(res["mean"]), f"{STATS[stat].lower()} esperados"),
             (f"P(superar {line:g})", ui.pct(res["p_over"], 1), "más que la línea"),
             (f"P(por debajo de {line:g})", ui.pct(res["p_under"], 1), "menos que la línea")]
    if res["p_push"] > 0:
        items.append((f"P(exactamente {line:g})", ui.pct(res["p_push"], 1), "empate con la línea"))
    ui.tiles(items)
    ui.show(_histogram(res["distribution"], line, STATS[stat]),
            alt=f"Distribución de {STATS[stat]}: {res['p_over']:.0%} supera {line:g}")
    with st.expander("Ver tabla"):
        st.dataframe(pd.DataFrame(res["distribution"]).rename(columns={"value": STATS[stat],
                                                                       "prob": "Probabilidad"}),
                     hide_index=True, column_config={"Probabilidad": st.column_config.NumberColumn(format="percent")})
    how = ("simulación Monte Carlo conjunta de PTS, REB y AST (respeta su correlación)" if stat == "PRA"
           else "distribución Binomial Negativa calibrada")
    st.caption(f"Cómo se calcula: {how}. {res['note']}")
    ui.footer(res["meta"])
