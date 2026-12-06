"""Dashboard principal: próximos partidos, probabilidades, marcadores proyectados y resumen."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from frontend import api, ui


def render() -> None:
    ui.setup_page()
    st.title("Próximos partidos")
    c1, c2, _ = st.columns([1, 1, 3])
    start = c1.date_input("Desde", value=date.today(), format="DD/MM/YYYY")
    days = c2.selectbox("Días", [1, 2, 3, 5, 7], index=2)

    data = ui.call(api.get, "/games", start=str(start), days=days)
    if data is None:
        return
    games = data["games"]
    if not games:
        st.info(f"No hay partidos programados entre el {start:%d/%m} y el {start + timedelta(days=days - 1):%d/%m}.")
        ui.footer({"disclaimer": data["disclaimer"]})
        return

    with_pred = [g for g in games if g.get("p_home_win") is not None]
    high = [g for g in with_pred if g.get("confidence") == "alta"]
    fav = [max(g["p_home_win"], 1 - g["p_home_win"]) for g in with_pred]
    ui.tiles([
        ("Partidos", str(len(games)), f"{len(with_pred)} con predicción"),
        ("Confianza alta", str(len(high)), "favorito con 70% o más"),
        ("Prob. media del favorito", ui.pct(sum(fav) / len(fav)) if fav else "—", "promedio de los partidos"),
        ("Datos hasta", with_pred[0]["data_as_of"] if with_pred else "—", "último partido procesado"),
    ])

    for day, items in pd.DataFrame(games).groupby("game_date", sort=True):
        st.subheader(ui.nice_date(day).capitalize())
        cols = st.columns(3)
        for i, g in enumerate(items.to_dict("records")):
            cols[i % 3].markdown(ui.game_card(g), unsafe_allow_html=True)

    st.subheader("Resumen de predicciones")
    if with_pred:
        df = pd.DataFrame(with_pred)
        table = pd.DataFrame({
            "Fecha": pd.to_datetime(df["game_date"]).dt.strftime("%d/%m"),
            "Partido": df["away_abbr"] + " @ " + df["home_abbr"],
            "P(local)": 100 * df["p_home_win"], "P(visitante)": 100 * df["p_away_win"], "Favorito": df["favorite"],
            "Confianza": df["confidence"], "Acierto histórico": 100 * df["confidence_hist_accuracy"],
            "Marcador proyectado": df["home_pts_pred"].round().astype(int).astype(str) + " - "
            + df["away_pts_pred"].round().astype(int).astype(str),
            "Margen (local)": df["margin_pred"].round(1), "Total": df["total_pred"].round(1),
        })
        st.dataframe(table, hide_index=True, height=36 * (len(table) + 1) + 4, column_config={
            "P(local)": st.column_config.ProgressColumn(format="%.0f%%", min_value=0, max_value=100),
            "P(visitante)": st.column_config.ProgressColumn(format="%.0f%%", min_value=0, max_value=100),
            "Acierto histórico": st.column_config.NumberColumn(format="%.0f%%",
                                                               help="Acierto del favorito en test con ese nivel"),
        })
        st.caption("Confianza alta = favorito con probabilidad de 70% o más. El acierto histórico se midió en "
                   "temporadas que el modelo nunca vio (2024-25 y 2025-26). Margen positivo = gana el local.")
    latest = max(with_pred, key=lambda g: g["generated_at"]) if with_pred else None
    ui.footer({"generated_at": latest["generated_at"], "season": latest["season"],
               "data_as_of": latest["data_as_of"], "disclaimer": data["disclaimer"]} if latest
              else {"disclaimer": data["disclaimer"]})
