"""Análisis de partidos: probabilidades, marcador proyectado y comparación de los dos equipos."""
from __future__ import annotations

from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from frontend import api, ui

LAST_N = 10
METRICS = [  # (columna, etiqueta, ¿porcentaje?)
    ("pts", "Puntos anotados", False), ("opp_pts", "Puntos permitidos", False), ("fg_pct", "% de campo", True),
    ("fg3_pct", "% de triples", True), ("reb", "Rebotes", False), ("ast", "Asistencias", False),
    ("tov", "Pérdidas", False), ("win", "% de victorias", True),
]


def _label(g: dict) -> str:
    return f"{pd.Timestamp(g['game_date']):%d/%m} · {g['away_abbr']} @ {g['home_abbr']}"


def _prob_bar(p: float, home: str, away: str) -> go.Figure:
    fig = go.Figure()
    for name, val, color in [(home, p, ui.HOME), (away, 1 - p, ui.AWAY)]:
        fig.add_bar(y=[""], x=[val], orientation="h", name=f"{name} ({'local' if color == ui.HOME else 'visitante'})",
                    marker=dict(color=color, line=dict(color=ui.SURFACE, width=2)),
                    text=[f"{name} {val:.0%}"], textposition="inside", insidetextanchor="middle",
                    textfont=dict(color="#ffffff", size=14),
                    hovertemplate=f"{name}: %{{x:.1%}}<extra></extra>")
    ui.layout(fig, height=130, legend=True)
    fig.update_layout(barmode="stack", legend=dict(traceorder="normal"))
    fig.update_xaxes(range=[0, 1], tickformat=".0%", showgrid=False)
    fig.update_yaxes(showgrid=False)
    return fig


def _team_summary(rows: list[dict]) -> dict:
    df = pd.DataFrame(rows)
    out = {c: df[c].mean() for c, _, _ in METRICS if c in df}
    out["win"] = df["win"].astype(float).mean()
    return out


def _comparison(home: str, away: str, hs: dict, as_: dict) -> go.Figure:
    fig = make_subplots(rows=2, cols=4, subplot_titles=[m[1] for m in METRICS], vertical_spacing=0.2,
                        horizontal_spacing=0.07)
    for i, (col, label, is_pct) in enumerate(METRICS):
        r, c = i // 4 + 1, i % 4 + 1
        for name, val, color in [(home, hs[col], ui.HOME), (away, as_[col], ui.AWAY)]:
            fig.add_bar(x=[name], y=[val], marker=dict(color=color, cornerradius=4), name=name, showlegend=False,
                        legendgroup=name, text=[f"{val:.1%}" if is_pct else f"{val:.1f}"], textposition="outside",
                        textfont=dict(color=ui.INK, size=12), cliponaxis=False,
                        hovertemplate=f"{name} · {label}: " + ("%{y:.1%}" if is_pct else "%{y:.1f}") + "<extra></extra>",
                        row=r, col=c)
        top = max(hs[col], as_[col]) * 1.25
        fig.update_yaxes(range=[0, top], showticklabels=False, row=r, col=c)
    ui.layout(fig, height=470, legend=False)  # el eje x ya nombra a cada equipo
    fig.update_annotations(font=dict(color=ui.INK_2, size=12))
    fig.update_xaxes(showgrid=False)
    return fig


def _trend(home: str, away: str, hrows: list[dict], arows: list[dict]) -> go.Figure:
    fig = go.Figure()
    for name, rows, color in [(home, hrows, ui.HOME), (away, arows, ui.AWAY)]:
        df = pd.DataFrame(rows).sort_values("game_date")
        fig.add_scatter(x=pd.to_datetime(df["game_date"]), y=df["pts"], mode="lines+markers", name=name,
                        line=dict(color=color, width=2), marker=dict(size=8, line=dict(color=ui.SURFACE, width=2)),
                        customdata=df[["opponent", "opp_pts"]],
                        hovertemplate=f"{name} %{{y}} - %{{customdata[1]}} %{{customdata[0]}}<br>%{{x|%d/%m}}<extra></extra>")
    ui.layout(fig, f"Puntos en los últimos {LAST_N} partidos", height=330)
    fig.update_xaxes(tickformat="%d/%m")
    return fig


def render() -> None:
    ui.setup_page()
    st.title("Análisis de partidos")
    data = ui.call(api.get, "/games", start=str(date.today()), days=7)
    if data is None:
        return
    games = data["games"]
    if not games:
        st.info("No hay partidos programados en los próximos 7 días.")
        return
    g = st.selectbox("Partido", games, format_func=_label)
    home, away = g["home_abbr"], g["away_abbr"]

    if g.get("p_home_win") is not None:
        pred = g
        meta = {k: g[k] for k in ("generated_at", "season", "data_as_of")} | {"disclaimer": data["disclaimer"]}
    else:
        pred = ui.call(api.post, "/predict/game", {"game_id": g["game_id"]})
        if pred is None:
            return
        meta = pred["meta"]

    st.markdown(f"**{ui.nice_date(g['game_date']).capitalize()} · {ui.local_time(g.get('game_time_utc'))}"
                f"{' · ' + g['arena'] if g.get('arena') else ''}**")
    ui.show(_prob_bar(pred["p_home_win"], home, away),
            alt=f"Probabilidad de victoria: {home} {pred['p_home_win']:.0%}, {away} {1 - pred['p_home_win']:.0%}")
    ui.tiles([
        (f"{home} (local)", ui.num(pred["home_pts_pred"], 0), "puntos proyectados"),
        (f"{away} (visitante)", ui.num(pred["away_pts_pred"], 0), "puntos proyectados"),
        ("Margen proyectado", f"{pred['margin_pred']:+.1f}", "positivo = gana el local"),
        ("Total proyectado", ui.num(pred["total_pred"]), "suma de ambos equipos"),
    ])
    st.caption(f"Favorito: **{pred['favorite']}** · confianza **{pred['confidence']}** (acierto histórico del "
               f"favorito con esta confianza: {ui.pct(pred['confidence_hist_accuracy'])}). Descanso: {home} "
               f"{pred.get('home_days_rest', '—')} días, {away} {pred.get('away_days_rest', '—')} días. El total y "
               "el marcador tienen mucha incertidumbre (error medio de ~15 puntos en el total).")

    st.subheader(f"Comparación: últimos {LAST_N} partidos")
    hrows = ui.call(api.get, f"/teams/{g['home_team_id']}/stats", last_n=LAST_N)
    arows = ui.call(api.get, f"/teams/{g['away_team_id']}/stats", last_n=LAST_N)
    if hrows and arows:
        hs, as_ = _team_summary(hrows), _team_summary(arows)
        ui.show(_comparison(home, away, hs, as_), alt="Comparación de promedios de los dos equipos")
        ui.show(_trend(home, away, hrows, arows), alt="Puntos por partido de ambos equipos")
        with st.expander("Ver tabla"):
            st.dataframe(pd.DataFrame({label: [hs[c], as_[c]] for c, label, _ in METRICS}, index=[home, away])
                         .round(3), width="stretch")
    ui.footer(meta)
