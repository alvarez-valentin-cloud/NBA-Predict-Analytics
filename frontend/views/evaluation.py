"""Evaluación del modelo: métricas en test, predicción frente a valor real, calibración y evolución mensual."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from frontend import api, ui

PLAYER_STATS = {"PTS": "Puntos", "REB": "Rebotes", "AST": "Asistencias", "PRA": "PTS + REB + AST"}


def _lookup(rows: list[dict]) -> dict:
    return {(r["target"], r["metric"]): r["value"] for r in rows}


def _scatter(rows: list[dict], label: str, unit: str) -> go.Figure:
    df = pd.DataFrame(rows)
    lo, hi = min(df["actual"].min(), df["predicted"].min()), max(df["actual"].max(), df["predicted"].max())
    fig = go.Figure()
    fig.add_scatter(x=[lo, hi], y=[lo, hi], mode="lines", name="Predicción perfecta",
                    line=dict(color=ui.INK_2, width=1), hoverinfo="skip")
    who = df["player_name"] if "player_name" in df else df["away_abbr"] + " @ " + df["home_abbr"]
    fig.add_scatter(x=df["predicted"], y=df["actual"], mode="markers", name=f"{len(df)} casos de test",
                    marker=dict(color=ui.HOME, size=8, opacity=0.45, line=dict(color=ui.SURFACE, width=1)),
                    customdata=pd.DataFrame({"w": who, "d": pd.to_datetime(df["game_date"]).dt.strftime("%d/%m/%Y")}),
                    hovertemplate="%{customdata[0]} (%{customdata[1]})<br>predicho %{x:.1f} · real %{y}<extra></extra>")
    ui.layout(fig, f"{label}: predicho frente a real", height=420)
    fig.update_xaxes(title=f"Predicho ({unit})")
    fig.update_yaxes(title=f"Real ({unit})")
    return fig


def _calibration(rows: list[dict], label: str) -> go.Figure:
    df = pd.DataFrame(rows)
    fig = go.Figure()
    fig.add_scatter(x=[0, 1], y=[0, 1], mode="lines", name="Calibración perfecta",
                    line=dict(color=ui.INK_2, width=1), hoverinfo="skip")
    fig.add_scatter(x=df["predicted"], y=df["observed"], mode="lines+markers", name="Modelo",
                    line=dict(color=ui.HOME, width=2), marker=dict(size=9, line=dict(color=ui.SURFACE, width=2)),
                    customdata=df[["n", "bin"]],
                    hovertemplate="tramo %{customdata[1]}<br>predicho %{x:.1%} · observado %{y:.1%}"
                                  "<br>%{customdata[0]} casos<extra></extra>")
    ui.layout(fig, label, height=380)
    fig.update_xaxes(range=[0, 1], tickformat=".0%", title="Probabilidad predicha")
    fig.update_yaxes(range=[0, 1], tickformat=".0%", title="Frecuencia observada")
    return fig


def _monthly(rows: list[dict], metric: str, label: str, fmt: str, ref: float | None = None,
             ref_label: str = "") -> go.Figure:
    df = pd.DataFrame(rows)
    df["month"] = pd.to_datetime(df["month"])
    # cortar la línea entre temporadas (julio-septiembre no hay partidos): no inventar continuidad
    gaps = df["month"].diff().dt.days > 62
    breaks = df.loc[gaps, ["month"]].assign(month=lambda d: d["month"] - pd.Timedelta(days=31))
    df = pd.concat([df, breaks], ignore_index=True).sort_values("month")
    fig = go.Figure()
    fig.add_scatter(x=df["month"], y=df[metric], mode="lines+markers", name=label, connectgaps=False,
                    line=dict(color=ui.HOME, width=2), marker=dict(size=8, line=dict(color=ui.SURFACE, width=2)),
                    customdata=df["n"], hovertemplate=f"%{{x|%b %Y}}: %{{y:{fmt}}} (%{{customdata}} casos)<extra></extra>")
    if ref is not None:
        fig.add_hline(y=ref, line=dict(color=ui.INK_2, width=1), annotation_position="top left",
                      annotation=dict(text=ref_label, font=dict(color=ui.INK_2)))
    ui.layout(fig, f"Evolución mensual en test: {label} (la línea se corta en el receso entre temporadas)",
              height=330, legend=False)
    fig.update_xaxes(tickformat="%b %Y")
    vals = df[metric].dropna().tolist() + ([ref] if ref is not None else [])
    pad = (max(vals) - min(vals)) * 0.15 or 0.05
    fig.update_yaxes(range=[min(vals) - pad, max(vals) + pad])
    fig.update_yaxes(tickformat=fmt.replace(":", ""))
    return fig


def _live(name: str) -> None:
    live = ui.call(api.get, "/model/metrics", name=name, split="live")
    rows = (live or {}).get("metrics", [])
    st.subheader("Seguimiento en vivo (predicciones guardadas contra resultados reales)")
    if not rows:
        st.info("Aún no hay predicciones guardadas de partidos ya terminados. Se llenará automáticamente cuando se "
                "carguen los resultados (python -m backend.database.loader).")
        return
    df = pd.DataFrame(rows)[["target", "metric", "value", "n", "computed_at"]]
    st.dataframe(df, hide_index=True, width="stretch")


def _games_tab() -> None:
    res = ui.call(api.get, "/model/metrics", name="games", split="test")
    if res is None:
        return
    m, model = _lookup(res["metrics"]), res["model"]
    st.caption(f"Modelo entrenado el {ui.generated(model['trained_at'])} · algoritmos: "
               f"{', '.join(f'{k}: {v}' for k, v in (model['algorithms'] or {}).items())} · test = temporadas "
               f"2024-25 y 2025-26 ({int(m.get(('_all', 'n_games'), 0))} partidos que el modelo nunca vio).")
    base = ("baseline_always_home", "accuracy")
    ui.tiles([
        ("Accuracy (victoria)", ui.pct(m[("win_calibrated", "accuracy")], 1), f"siempre local: {ui.pct(m[base], 1)}"),
        ("F1", ui.num(m[("win_calibrated", "f1")], 3), "victoria local como clase positiva"),
        ("ROC-AUC", ui.num(m[("win_calibrated", "roc_auc")], 3), "0.5 = azar"),
        ("Brier", ui.num(m[("win_calibrated", "brier")], 3),
         f"menor es mejor · siempre local: {ui.num(m[('baseline_always_home', 'brier')], 3)}"),
    ])
    st.write("")
    reg = pd.DataFrame([
        {"Objetivo": label, "MAE": m.get((t, "mae")), "RMSE": m.get((t, "rmse")), "R²": m.get((t, "r2")),
         # texto: Streamlit muestra "None" en celdas numéricas vacías
         "MAE de referencia": f"{m[(b, 'mae')]:.2f}" if b and (b, "mae") in m else "—"}
        for t, label, b in [("margin", "Margen (local - visitante)", "baseline_mean_margin"),
                            ("total", "Total de puntos", "baseline_mean_total"),
                            ("home_pts", "Puntos del local", None), ("away_pts", "Puntos del visitante", None)]])
    st.dataframe(reg, hide_index=True, width="stretch", column_config={
        "MAE": st.column_config.NumberColumn(format="%.2f"), "RMSE": st.column_config.NumberColumn(format="%.2f"),
        "R²": st.column_config.NumberColumn(format="%.3f"),
        "MAE de referencia": st.column_config.TextColumn(
            help="Predecir siempre el promedio de entrenamiento (— = sin referencia)")})
    st.caption("El total de puntos es el objetivo más difícil (R² bajo): el ritmo y el acierto de una noche varían mucho.")

    c1, c2 = st.columns(2)
    with c1:
        cal = ui.call(api.get, "/model/calibration", name="games")
        if cal:
            ui.show(_calibration(cal, "Calibración de la probabilidad de victoria local"),
                    alt="Probabilidad predicha frente a frecuencia observada")
    with c2:
        sc = ui.call(api.get, "/model/test-predictions", name="games", target="MARGIN", limit=1500)
        if sc:
            ui.show(_scatter(sc["rows"], "Margen", "puntos"), alt="Margen predicho frente a real")
    perf = ui.call(api.get, "/model/performance", name="games", target="WIN")
    if perf:
        ui.show(_monthly(perf, "accuracy", "accuracy", ":.0%", m[base], "siempre gana el local"),
                alt="Accuracy por mes")
        with st.expander("Ver tabla mensual"):
            st.dataframe(pd.DataFrame(perf).round(3), hide_index=True, width="stretch")
    _live("games")


def _players_tab() -> None:
    res = ui.call(api.get, "/model/metrics", name="players", split="test")
    if res is None:
        return
    m, model = _lookup(res["metrics"]), res["model"]
    st.caption(f"Modelo entrenado el {ui.generated(model['trained_at'])} · test = temporadas 2024-25 y 2025-26. "
               "Referencia = promedio de los últimos 10 partidos del jugador.")
    table = pd.DataFrame([{
        "Estadística": label, "MAE": m.get((s, "regression.mae")), "RMSE": m.get((s, "regression.rmse")),
        "R²": m.get((s, "regression.r2")), "RMSE referencia (L10)": m.get((s, "naive.last10.rmse")),
        "Brier P(superar)": m.get((s, "probability_calibration.brier")),
        "Brier sin modelo": m.get((s, "probability_calibration.brier_climatology")),
        "Cobertura 80%": m.get((s, "probability_calibration.coverage_80_pit")),
    } for s, label in PLAYER_STATS.items()])
    st.dataframe(table.round(3), hide_index=True, width="stretch", column_config={
        "Brier sin modelo": st.column_config.NumberColumn(help="Usar la frecuencia base sin modelo (climatología)"),
        "Cobertura 80%": st.column_config.NumberColumn(
            help="Proporción de resultados dentro del rango 10%-90% medida con PIT; lo ideal es 0.80")})
    st.caption("La mejora sobre el promedio de los últimos 10 es modesta (es lo normal en estadísticas individuales: "
               "gran parte de la variación de un partido es azar). La calibración de probabilidades sí es buena.")

    stat = st.radio("Estadística", list(PLAYER_STATS), horizontal=True, format_func=lambda s: PLAYER_STATS[s])
    c1, c2 = st.columns(2)
    with c1:
        sc = ui.call(api.get, "/model/test-predictions", name="players", target=stat, limit=1500)
        if sc:
            ui.show(_scatter(sc["rows"], PLAYER_STATS[stat], stat), alt=f"{stat} predicho frente a real")
    with c2:
        cal = ui.call(api.get, "/model/calibration", name="players", stat=stat)
        if cal:
            ui.show(_calibration(cal, f"Calibración de P(superar la línea) · {stat}"),
                    alt="Probabilidad de superar la línea: predicha frente a observada")
    perf = ui.call(api.get, "/model/performance", name="players", target=stat)
    if perf:
        ui.show(_monthly(perf, "mae", f"MAE de {stat}", ":.2f"), alt=f"MAE mensual de {stat}")
    _live("players")


def render() -> None:
    ui.setup_page()
    st.title("Evaluación del modelo")
    st.markdown("Métricas medidas en **temporadas que el modelo nunca vio** (partición temporal, sin fuga de datos).")
    t1, t2 = st.tabs(["Partidos", "Jugadores"])
    with t1:
        _games_tab()
    with t2:
        _players_tab()
    ui.footer(None, "Las métricas pasadas no garantizan el rendimiento futuro.")
