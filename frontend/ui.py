"""
Estilo y componentes compartidos del dashboard.

Paleta: pasos oscuros de la paleta de referencia (validada contra la superficie #191919, que es el fondo del tema).
  local / superar = azul (#338ced), visitante / por debajo = naranja (#e76624): siempre el mismo significado.
Sin logos de equipos (marcas): insignias con la abreviatura.
"""
from __future__ import annotations

from datetime import datetime
from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from frontend.api import ApiError

SURFACE = "#191919"
CARD = "#222222"
INK = "#efefef"
INK_2 = "#9c9c9c"
GRID = "#303030"
AXIS = "#474747"
HOME = "#338ced"     # serie 1: local, superar la línea, valor del modelo
AWAY = "#e76624"     # serie 2: visitante, quedar por debajo
NEUTRAL = "#9c9c9c"  # empate en la línea / referencias
TZ = "America/Mexico_City"
FONT = 'system-ui, -apple-system, "Segoe UI", sans-serif'

CSS = f"""
<style>
.block-container {{padding-top: 2.2rem; max-width: 1250px;}}
.nba-card {{background:{CARD}; border:1px solid rgba(255,255,255,0.10); border-radius:12px; padding:14px 16px;
           margin-bottom:12px;}}
.nba-meta {{color:{INK_2}; font-size:0.8rem; margin-bottom:8px; display:flex; justify-content:space-between;
           gap:8px; flex-wrap:wrap;}}
.nba-row {{display:flex; align-items:center; justify-content:space-between; gap:10px;}}
.nba-team {{display:flex; align-items:center; gap:10px; min-width:0;}}
.nba-badge {{display:inline-flex; align-items:center; justify-content:center; width:44px; height:44px;
            border-radius:50%; font-weight:700; font-size:0.85rem; color:#ffffff; flex-shrink:0;
            border:2px solid rgba(255,255,255,0.18); background:#2c2c2c;}}
.nba-badge.home {{box-shadow: inset 0 -4px 0 {HOME};}}
.nba-badge.away {{box-shadow: inset 0 -4px 0 {AWAY};}}
.nba-side {{color:{INK_2}; font-size:0.72rem; text-transform:uppercase; letter-spacing:0.04em;}}
.nba-score {{font-size:1.35rem; font-weight:700; color:{INK};}}
.nba-pct {{font-size:1.05rem; font-weight:700; color:{INK};}}
.nba-bar {{display:flex; height:10px; border-radius:5px; overflow:hidden; margin:10px 0 6px 0; gap:2px;}}
.nba-bar > div:first-child {{background:{HOME}; border-radius:5px 0 0 5px;}}
.nba-bar > div:last-child {{background:{AWAY}; border-radius:0 5px 5px 0;}}
.nba-pill {{display:inline-block; padding:2px 9px; border-radius:999px; font-size:0.75rem; font-weight:600;
           border:1px solid rgba(255,255,255,0.18); color:{INK};}}
.nba-pill.alta {{background:rgba(51,140,237,0.18);}}
.nba-pill.media {{background:rgba(156,156,156,0.15);}}
.nba-foot {{color:{INK_2}; font-size:0.78rem; border-top:1px solid {GRID}; margin-top:28px; padding-top:10px;}}
.nba-tile {{background:{CARD}; border:1px solid rgba(255,255,255,0.10); border-radius:12px; padding:12px 14px;}}
.nba-tile .lbl {{color:{INK_2}; font-size:0.78rem;}}
.nba-tile .val {{color:{INK}; font-size:1.7rem; font-weight:700; line-height:1.2;}}
.nba-tile .sub {{color:{INK_2}; font-size:0.78rem;}}
</style>
"""


def setup_page() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


# --------------------------------------------------------------------------------------------- formato
def pct(p: float | None, digits: int = 0) -> str:
    return "—" if p is None else f"{100 * p:.{digits}f}%"


def num(x: float | None, digits: int = 1) -> str:
    return "—" if x is None else f"{x:.{digits}f}"


def local_time(ts: str | None) -> str:
    if not ts:
        return "hora por confirmar"
    t = pd.Timestamp(ts)
    t = t.tz_localize("UTC") if t.tzinfo is None else t
    return t.tz_convert(TZ).strftime("%H:%M") + " (CDMX)"


def nice_date(d: str | datetime) -> str:
    dias = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
    meses = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    t = pd.Timestamp(d)
    return f"{dias[t.weekday()]} {t.day} {meses[t.month - 1]} {t.year}"


def generated(ts: str) -> str:
    t = pd.Timestamp(ts)
    t = t.tz_localize("UTC") if t.tzinfo is None else t
    return t.tz_convert(TZ).strftime("%d/%m/%Y %H:%M") + " (CDMX)"


# --------------------------------------------------------------------------------------------- componentes
def badge(abbr: str, side: str) -> str:
    return f'<span class="nba-badge {side}" title="{escape(abbr)}">{escape(abbr)}</span>'


def game_card(g: dict) -> str:
    """Tarjeta de partido: insignias, probabilidades (barra dividida), marcador proyectado y confianza."""
    p = g.get("p_home_win")
    head = (f'<div class="nba-meta"><span>{local_time(g.get("game_time_utc"))}</span>'
            f'<span>{escape(g.get("arena") or "")}</span></div>')

    def side(abbr, label, kind, prob, pts):
        return (f'<div class="nba-team">{badge(abbr, kind)}<div><div class="nba-pct">{pct(prob)}</div>'
                f'<div class="nba-side">{label}</div></div></div>'
                f'<div class="nba-score">{num(pts, 0) if pts is not None else ""}</div>')

    if p is None:
        body = (f'<div class="nba-row">{side(g["home_abbr"], "Local", "home", None, None)}</div>'
                f'<div class="nba-row">{side(g["away_abbr"], "Visitante", "away", None, None)}</div>'
                f'<div class="nba-meta" style="margin-top:8px">Sin predicción guardada todavía</div>')
        return f'<div class="nba-card">{head}{body}</div>'
    bar = (f'<div class="nba-bar" role="img" aria-label="Local {pct(p)}, visitante {pct(1 - p)}">'
           f'<div style="width:{100 * p:.1f}%"></div><div style="width:{100 * (1 - p):.1f}%"></div></div>')
    conf = g.get("confidence") or "media"
    foot = (f'<div class="nba-meta" style="margin:6px 0 0 0"><span>Favorito: <b>{escape(g["favorite"])}</b> '
            f'<span class="nba-pill {conf}">confianza {conf}</span></span>'
            f'<span>acierto histórico con esta confianza: {pct(g.get("confidence_hist_accuracy"))}</span></div>')
    body = (f'<div class="nba-row">{side(g["home_abbr"], "Local", "home", p, g.get("home_pts_pred"))}</div>'
            f'{bar}<div class="nba-row">{side(g["away_abbr"], "Visitante", "away", 1 - p, g.get("away_pts_pred"))}'
            f'</div>{foot}')
    return f'<div class="nba-card">{head}{body}</div>'


def tile(label: str, value: str, sub: str = "") -> str:
    return (f'<div class="nba-tile"><div class="lbl">{escape(label)}</div><div class="val">{escape(value)}</div>'
            f'<div class="sub">{escape(sub)}</div></div>')


def tiles(items: list[tuple[str, str, str]]) -> None:
    cols = st.columns(len(items))
    for col, (label, value, sub) in zip(cols, items):
        col.markdown(tile(label, value, sub), unsafe_allow_html=True)
    st.write("")


def footer(meta: dict | None = None, extra: str = "") -> None:
    """Fecha de generación, temporada y advertencia (obligatorio en toda vista con predicciones)."""
    parts = []
    if meta:
        if meta.get("generated_at"):
            parts.append(f"Generado: {generated(meta['generated_at'])}")
        if meta.get("season"):
            parts.append(f"Temporada {meta['season']}")
        if meta.get("data_as_of"):
            parts.append(f"datos hasta {meta['data_as_of']}")
    disclaimer = (meta or {}).get("disclaimer") or (
        "Proyecciones estadísticas con fines educativos. No son certezas ni recomendaciones de apuesta.")
    text = " · ".join(parts)
    st.markdown(f'<div class="nba-foot">{escape(text)}{"<br>" if text else ""}⚠️ {escape(disclaimer)} '
                f'Sin dinero ni apuestas reales. {escape(extra)}</div>', unsafe_allow_html=True)


def call(fn, *args, **kwargs):
    """Llama a la API y muestra el error en pantalla (devuelve None si falla)."""
    try:
        return fn(*args, **kwargs)
    except ApiError as exc:
        if exc.status in (404, 422):
            st.warning(str(exc))
        else:
            st.error(str(exc))
        return None


# --------------------------------------------------------------------------------------------- gráficas
def layout(fig: go.Figure, title: str | None = None, height: int = 340, legend: bool = True) -> go.Figure:
    """Estilo común: fondo de la superficie, rejilla fina recesiva, tipografía del sistema, leyenda arriba."""
    fig.update_layout(
        template="plotly_dark", paper_bgcolor=SURFACE, plot_bgcolor=SURFACE, height=height,
        font=dict(family=FONT, color=INK, size=13),
        title=dict(text=title, font=dict(size=15, color=INK), x=0, xanchor="left") if title else None,
        margin=dict(l=8, r=8, t=56 if title else 24, b=8), showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.0, x=0, xanchor="left", font=dict(color=INK_2),
                    bgcolor="rgba(0,0,0,0)"),
        hoverlabel=dict(bgcolor=CARD, font=dict(color=INK, family=FONT), bordercolor=AXIS),
        bargap=0.35, bargroupgap=0.08,
    )
    fig.update_xaxes(gridcolor=GRID, gridwidth=1, linecolor=AXIS, zeroline=False, tickfont=dict(color=INK_2),
                     title_font=dict(color=INK_2))
    fig.update_yaxes(gridcolor=GRID, gridwidth=1, linecolor=AXIS, zeroline=False, tickfont=dict(color=INK_2),
                     title_font=dict(color=INK_2))
    return fig


def legend_above_subplots(fig: go.Figure) -> go.Figure:
    """En figuras con subtítulos (make_subplots) la leyenda va más arriba para no taparlos."""
    fig.update_layout(legend=dict(y=1.16), margin=dict(t=90))
    return fig


def show(fig: go.Figure, alt: str | None = None) -> None:
    """theme=None: respeta el estilo propio (el tema de Streamlit lo reemplazaría). alt: texto para lectores."""
    st.plotly_chart(fig, width="stretch", theme=None, alt=alt,
                    config={"displaylogo": False, "displayModeBar": False})
