"""
Genera las partes de la documentación que salen de datos reales, para que no se copien cifras a mano:

  docs/academico/07_diccionario_de_datos.md   columnas de data/processed, variables del modelo y tablas de PostgreSQL
  docs/academico/11_evaluacion_de_modelos.md  métricas de models/saved/metrics_*.json
  docs/academico/15_documentacion_api.md      endpoints tomados del esquema OpenAPI de la propia API

Uso (Windows y Ubuntu):  python -m scripts.build_docs      (volver a ejecutar tras reentrenar o cambiar la API)
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

import pandas as pd

OUT = Path("docs/academico")
PROCESSED = Path("data/processed")
SAVED = Path("models/saved")

# ------------------------------------------------------------------------------------------- descripciones
COLUMNS = {
    "SEASON_ID": "Identificador de temporada de NBA.com (p. ej. 22026)",
    "TEAM_ID": "Identificador del equipo (NBA.com)", "TEAM_ABBREVIATION": "Abreviatura del equipo (p. ej. DEN)",
    "TEAM_NAME": "Nombre del equipo", "PLAYER_ID": "Identificador del jugador (NBA.com)",
    "PLAYER_NAME": "Nombre del jugador", "GAME_ID": "Identificador del partido (prefijo 002 = temporada regular)",
    "GAME_DATE": "Fecha del partido", "MATCHUP": "Texto del enfrentamiento ('DEN vs. SAC' local, 'DEN @ SAC' visitante)",
    "WL": "Resultado (W/L)", "MIN": "Minutos jugados", "FGM": "Tiros de campo anotados", "FGA": "Tiros de campo intentados",
    "FG_PCT": "Porcentaje de tiro de campo (recalculado FGM/FGA)", "FG3M": "Triples anotados",
    "FG3A": "Triples intentados", "FG3_PCT": "Porcentaje de triples (recalculado)", "FTM": "Tiros libres anotados",
    "FTA": "Tiros libres intentados", "FT_PCT": "Porcentaje de tiros libres (recalculado)",
    "OREB": "Rebotes ofensivos", "DREB": "Rebotes defensivos", "REB": "Rebotes totales", "AST": "Asistencias",
    "STL": "Robos", "BLK": "Tapones", "TOV": "Pérdidas de balón", "PF": "Faltas personales", "PTS": "Puntos",
    "PLUS_MINUS": "Diferencia de puntos con el jugador/equipo en cancha", "FANTASY_PTS": "Puntos de fantasía (NBA.com)",
    "VIDEO_AVAILABLE": "Indicador de video en NBA.com", "SEASON": "Temporada (p. ej. 2026-27)",
    "SEASON_TYPE": "Tipo de temporada (Regular Season, Playoffs)", "EXTRACTED_AT": "Fecha y hora de extracción (UTC)",
    "IS_HOME": "1 si juega de local", "DAYS_SINCE_LAST": "Días desde el partido anterior del equipo (tope 7)",
    "B2B": "1 si juega en días consecutivos (back-to-back)", "OPP_TEAM_ID": "Identificador del rival",
    "OPP_PTS": "Puntos del rival", "OPP_FG_PCT": "Porcentaje de tiro del rival", "OPP_FG3_PCT": "Porcentaje de triples del rival",
    "OPP_REB": "Rebotes del rival", "OPP_TOV": "Pérdidas del rival", "WIN": "1 si ganó",
    "PRA": "Puntos + rebotes + asistencias", "IS_OUTLIER": "Marcado como atípico (se conserva, no se elimina)",
    "HOME_TEAM_ID": "Equipo local", "HOME_ABBR": "Abreviatura del local", "HOME_PTS": "Puntos del local",
    "AWAY_TEAM_ID": "Equipo visitante", "AWAY_ABBR": "Abreviatura del visitante", "AWAY_PTS": "Puntos del visitante",
    "HOME_WIN": "1 si ganó el local", "MARGIN": "Margen: puntos local - visitante", "TOTAL": "Puntos totales del partido",
}
TABLE_DESC = {
    "games": "Un renglón por partido (temporada regular y playoffs): marcador y objetivos de los modelos.",
    "team_games": "Un renglón por equipo y partido: estadísticas de caja, localía, descanso y datos del rival.",
    "player_games": "Un renglón por jugador y partido: estadísticas de caja, PRA, localía y rival.",
}
STAT_NAMES = {"PTS": "puntos", "OPP_PTS": "puntos permitidos", "FG_PCT": "% de tiro", "FG3_PCT": "% de triples",
              "OREB": "rebotes ofensivos", "DREB": "rebotes defensivos", "REB": "rebotes", "AST": "asistencias",
              "TOV": "pérdidas", "PLUS_MINUS": "+/-", "WIN": "% de victorias", "OPP_FG_PCT": "% de tiro permitido",
              "PRA": "PTS+REB+AST", "MIN": "minutos", "FGA": "tiros intentados", "FG3A": "triples intentados"}
TARGETS = {"HOME_WIN": "1 si gana el local (clasificación)", "HOME_PTS": "puntos del local",
           "AWAY_PTS": "puntos del visitante", "MARGIN": "margen local - visitante (regresión)",
           "TOTAL": "puntos totales (regresión)", "Y_PTS": "puntos del jugador en el partido",
           "Y_REB": "rebotes del jugador", "Y_AST": "asistencias del jugador", "Y_PRA": "PTS+REB+AST del jugador",
           "Y_MIN": "minutos del jugador (no se usa como objetivo final)"}


def describe_feature(name: str) -> str:
    """Descripción a partir de la convención de nombres de etl/features.py (todas usan solo partidos anteriores)."""
    special = {
        "H2H_GAMES": "Enfrentamientos directos previos entre ambos equipos",
        "HOME_H2H_WINRATE": "% de victorias del local en enfrentamientos directos previos",
        "VS_OPP_GAMES": "Partidos previos del jugador contra este rival",
        "PRIOR_GAMES": "Partidos previos del jugador en el historial",
        "PLAYER_DAYS_SINCE_LAST": "Días desde el partido anterior del jugador (tope 30)",
    }
    if name in special:
        return special[name]
    prefix, rest = "", name
    for p, label in [("HOME_", "Local: "), ("AWAY_", "Visitante: "), ("DIFF_", "Diferencia local - visitante: "),
                     ("TEAM_", "Equipo del jugador: "), ("OPPT_", "Equipo rival: ")]:
        if name.startswith(p):
            prefix, rest = label, name[len(p):]
            break
    if rest == "DAYS_SINCE_LAST":
        return prefix + "días de descanso"
    if rest == "B2B":
        return prefix + "1 si juega back-to-back"
    if rest == "GAMES_PLAYED_SEASON":
        return prefix + "partidos jugados en la temporada"
    m = re.match(r"(.+)_(L5|L10|SEASON|VS_OPP|SAME_VENUE)$", rest)
    if not m:
        return prefix + rest
    stat, kind = m.groups()
    label = STAT_NAMES.get(stat, stat)
    kinds = {"L5": "promedio de los 5 partidos anteriores", "L10": "promedio de los 10 partidos anteriores",
             "SEASON": "promedio de la temporada hasta el partido anterior, mezclado con la temporada previa "
                       "(peso 10 partidos)",
             "VS_OPP": "promedio previo contra este rival", "SAME_VENUE": "promedio previo en el mismo tipo de sede"}
    return f"{prefix}{label}: {kinds[kind]}"


def _md_table(rows: list[dict], cols: list[str]) -> str:
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        out.append("| " + " | ".join(str(r.get(c, "")).replace("|", "\\|") for c in cols) + " |")
    return "\n".join(out)


def _header(title: str) -> str:
    return (f"# {title}\n\n> Generado automáticamente con `python -m scripts.build_docs` el "
            f"{datetime.now():%Y-%m-%d %H:%M} a partir de los archivos del proyecto. No editar a mano.\n\n")


# ------------------------------------------------------------------------------------------- 07 diccionario
def data_dictionary() -> str:
    s = _header("7. Diccionario de datos")
    s += ("Fuente: NBA.com mediante la librería `nba_api` (endpoints `leaguegamelog` y `scheduleleaguev2`), "
          "temporadas 2015-16 a 2026-27. Formato de almacenamiento: Parquet (`data/`, copia en S3) y PostgreSQL.\n\n")
    s += "## 7.1 Tablas procesadas (`data/processed/`)\n\n"
    for name in ("games", "team_games", "player_games"):
        df = pd.read_parquet(PROCESSED / f"{name}.parquet")
        s += f"### {name}.parquet\n\n{TABLE_DESC[name]} Filas: **{len(df):,}**.\n\n"
        rows = []
        for c in df.columns:
            col = df[c]
            ex = col.dropna()
            example = "" if ex.empty else str(ex.iloc[len(ex) // 2])[:30]
            rows.append({"Columna": f"`{c}`", "Tipo": str(col.dtype), "Nulos": f"{col.isna().mean():.1%}",
                         "Ejemplo": example, "Descripción": COLUMNS.get(c, "")})
        s += _md_table(rows, ["Columna", "Tipo", "Nulos", "Ejemplo", "Descripción"]) + "\n\n"

    catalog = json.loads(Path("data/features/feature_catalog.json").read_text(encoding="utf-8"))
    s += "## 7.2 Variables de los modelos (`data/features/`)\n\n"
    s += ("Regla común: **toda variable usa solo partidos anteriores** (`shift(1)` antes de cada promedio), así que el "
          "resultado del propio partido nunca entra en sus variables. Las ventanas L5 y L10 requieren al menos 2 y 5 "
          "partidos previos.\n\n")
    for key, title in [("game_model", "Modelo de partidos"), ("player_model", "Modelo de jugadores")]:
        feats, targets = catalog[key]["features"], catalog[key]["targets"]
        s += f"### {title}: {len(feats)} variables\n\nObjetivos: " + ", ".join(
            f"`{t}` ({TARGETS.get(t, '')})" for t in targets) + ".\n\n"
        s += _md_table([{"Variable": f"`{f}`", "Descripción": describe_feature(f)} for f in feats],
                       ["Variable", "Descripción"]) + "\n\n"

    s += "## 7.3 Base de datos PostgreSQL\n\n"
    from backend.database.models import Base
    for table in Base.metadata.sorted_tables:
        s += f"### {table.name}\n\n"
        rows = []
        for c in table.columns:
            fk = ", ".join(f"→ `{f.column.table.name}.{f.column.name}`" for f in c.foreign_keys)
            rows.append({"Columna": f"`{c.name}`", "Tipo": str(c.type), "Llave": "PK" if c.primary_key else fk,
                         "Nulo": "sí" if c.nullable else "no"})
        s += _md_table(rows, ["Columna", "Tipo", "Llave", "Nulo"]) + "\n\n"
    return s


# ------------------------------------------------------------------------------------------- 11 evaluación
def evaluation() -> str:
    g = json.loads((SAVED / "metrics_games.json").read_text(encoding="utf-8"))
    p = json.loads((SAVED / "metrics_players.json").read_text(encoding="utf-8"))
    f3 = lambda x: f"{x:.3f}"   # noqa: E731
    f4 = lambda x: f"{x:.4f}"   # noqa: E731
    s = _header("11. Evaluación de modelos")
    s += (f"Modelos entrenados el {g['trained_at'][:10]} (partidos) y {p['trained_at'][:10]} (jugadores) con "
          f"scikit-learn {g['sklearn']}. Partición temporal: **train** 2015-16 a 2022-23, **validación** 2023-24 "
          "(selección de algoritmo y calibración), **test** 2024-25 y 2025-26 (evaluación final, nunca vista). "
          "Solo temporada regular.\n\n")
    s += "## 11.1 Partidos: selección en validación (2023-24)\n\n"
    rows = [{"Algoritmo": k, "Accuracy": f3(v["accuracy"]), "ROC-AUC": f3(v["roc_auc"]), "Brier": f4(v["brier"]),
             "Log loss": f4(v["log_loss"])} for k, v in g["selection_validation"]["win"].items()]
    b = g["selection_validation"]["baseline_always_home"]
    rows.append({"Algoritmo": "*Referencia: siempre gana el local*", "Accuracy": f3(b["accuracy"]), "ROC-AUC": "0.500",
                 "Brier": f4(b["brier"]), "Log loss": f4(b["log_loss"])})
    s += "Victoria local (criterio de selección: Brier, porque se publican probabilidades):\n\n"
    s += _md_table(rows, ["Algoritmo", "Accuracy", "ROC-AUC", "Brier", "Log loss"]) + "\n\n"
    for tgt, label in [("MARGIN", "Margen"), ("TOTAL", "Total de puntos")]:
        rows = [{"Algoritmo": k, "MAE": f"{v['mae']:.2f}", "RMSE": f"{v['rmse']:.2f}", "R²": f3(v["r2"])}
                for k, v in g["selection_validation"][tgt].items()]
        s += f"{label}:\n\n" + _md_table(rows, ["Algoritmo", "MAE", "RMSE", "R²"]) + "\n\n"
    s += "Seleccionados: " + ", ".join(f"{k} = **{v}**" for k, v in g["selected"].items()) + ".\n\n"

    t = g["test"]
    s += f"## 11.2 Partidos: resultado en test ({t['n_games']:,} partidos nunca vistos)\n\n"
    rows = []
    for k, label in [("win_calibrated", "Modelo calibrado (Platt), el publicado"), ("win_raw", "Modelo sin calibrar"),
                     ("baseline_always_home", "Referencia: siempre local")]:
        v = t[k]
        rows.append({"Victoria local": label, "Accuracy": f3(v["accuracy"]), "Precisión": f3(v["precision"]),
                     "Recall": f3(v["recall"]), "F1": f3(v["f1"]), "ROC-AUC": f3(v["roc_auc"]),
                     "Brier": f4(v["brier"])})
    s += _md_table(rows, ["Victoria local", "Accuracy", "Precisión", "Recall", "F1", "ROC-AUC", "Brier"]) + "\n\n"
    rows = []
    for k, label, base in [("margin", "Margen", "baseline_mean_margin"), ("total", "Total", "baseline_mean_total"),
                           ("home_pts", "Puntos del local", None), ("away_pts", "Puntos del visitante", None)]:
        v = t[k]
        rows.append({"Objetivo": label, "MAE": f"{v['mae']:.2f}", "RMSE": f"{v['rmse']:.2f}", "R²": f3(v["r2"]),
                     "MAE de referencia (promedio)": f"{t[base]['mae']:.2f}" if base else "—"})
    s += _md_table(rows, ["Objetivo", "MAE", "RMSE", "R²", "MAE de referencia (promedio)"]) + "\n\n"
    s += "Calibración en test (probabilidad predicha frente a frecuencia observada de victoria local):\n\n"
    s += _md_table([{"Tramo": c["bin"], "Partidos": c["n"], "Predicho": f"{c['predicted']:.1%}",
                     "Observado": f"{c['observed']:.1%}"} for c in t["calibration_table"]],
                   ["Tramo", "Partidos", "Predicho", "Observado"]) + "\n\n"
    tg = pd.read_parquet(SAVED / "test_predictions_games.parquet")
    pcol = next(c for c in ("P_HOME", "P_HOME_WIN", "PROB") if c in tg.columns)
    fav = tg[pcol].where(tg[pcol] >= 0.5, 1 - tg[pcol])
    hit = (tg[pcol] >= 0.5) == tg["HOME_WIN"].astype(bool)
    s += "Niveles de confianza publicados en el dashboard (acierto histórico en test):\n\n"
    s += _md_table([{"Nivel": "media (favorito < 70%)", "Partidos": int((fav < 0.7).sum()),
                     "Acierto": f"{hit[fav < 0.7].mean():.1%}"},
                    {"Nivel": "alta (favorito ≥ 70%)", "Partidos": int((fav >= 0.7).sum()),
                     "Acierto": f"{hit[fav >= 0.7].mean():.1%}"}], ["Nivel", "Partidos", "Acierto"]) + "\n\n"

    s += "## 11.3 Jugadores: selección en validación (2023-24)\n\n"
    rows = []
    for tgt, d in p["selection_validation"].items():
        for k, v in d.items():
            rows.append({"Objetivo": tgt, "Algoritmo": k, "MAE": f"{v['mae']:.3f}", "RMSE": f"{v['rmse']:.3f}",
                         "R²": f3(v["r2"])})
    s += _md_table(rows, ["Objetivo", "Algoritmo", "MAE", "RMSE", "R²"]) + "\n\n"
    s += "Seleccionados: " + ", ".join(f"{k} = **{v}**" for k, v in p["selected"].items()) + \
         " (PRA = suma de las tres proyecciones).\n\n"
    s += "## 11.4 Jugadores: resultado en test\n\n"
    rows = []
    for tgt, v in p["test_regression"].items():
        nv = p["naive_test"].get(tgt, {})
        rows.append({"Objetivo": tgt, "MAE": f"{v['mae']:.2f}", "RMSE": f"{v['rmse']:.2f}", "R²": f3(v["r2"]),
                     "RMSE prom. últimos 10": f"{nv['last10']['rmse']:.2f}" if "last10" in nv else "—",
                     "RMSE prom. temporada": f"{nv['season']['rmse']:.2f}" if "season" in nv else "—"})
    s += _md_table(rows, ["Objetivo", "MAE", "RMSE", "R²", "RMSE prom. últimos 10", "RMSE prom. temporada"]) + "\n\n"
    s += ("Probabilidades de líneas X.5 (distribución Binomial Negativa con dispersión por nivel y recalibración G; "
          "PRA por Monte Carlo con cópula gaussiana). Brier: menor es mejor; *climatología* = predecir siempre la "
          "frecuencia base. Cobertura PIT del intervalo 10%-90%: la meta es 0.80.\n\n")
    rows = [{"Estadística": k, "Casos": f"{v['n_cases']:,}", "Brier": f4(v["brier"]),
             "Brier climatología": f4(v["brier_climatology"]), "ECE": f4(v["ece"]),
             "Cobertura PIT 80%": f3(v["coverage_80_pit"])} for k, v in p["test_probability_calibration"].items()]
    s += _md_table(rows, ["Estadística", "Casos", "Brier", "Brier climatología", "ECE", "Cobertura PIT 80%"]) + "\n\n"
    return s


# ------------------------------------------------------------------------------------------- 15 API
def api_docs() -> str:
    from backend.main import create_app
    spec = create_app(load_predictor=None).openapi()
    s = _header("15. Documentación de la API")
    s += ("API REST con FastAPI. Documentación interactiva: `/docs` (Swagger) y `/redoc` en local "
          "(`http://127.0.0.1:8000/docs`); en la EC2 bajo el prefijo `/api` (`http://<IP>/api/docs`).\n\n"
          "Códigos de error: **404** recurso inexistente, **422** validación o predicción imposible (mensaje en "
          "español), **503** sin base de datos o sin modelos (la API arranca igual y lo informa en `/health`).\n\n")
    rows = []
    for path, methods in spec["paths"].items():
        for method, op in methods.items():
            params = ", ".join(f"`{p['name']}`" + ("" if p.get("required") else "?") for p in op.get("parameters", []))
            body = ""
            if "requestBody" in op:
                ref = op["requestBody"]["content"]["application/json"]["schema"].get("$ref", "")
                body = f"`{ref.split('/')[-1]}`"
            rows.append({"Método": method.upper(), "Ruta": f"`{path}`", "Descripción": op.get("summary", ""),
                         "Parámetros": params, "Cuerpo": body, "Grupo": ", ".join(op.get("tags", []))})
    s += "## Endpoints\n\n(`?` = parámetro opcional)\n\n"
    s += _md_table(rows, ["Método", "Ruta", "Descripción", "Parámetros", "Cuerpo", "Grupo"]) + "\n\n"
    s += "## Esquemas de entrada (POST)\n\n"
    for name, sch in spec["components"]["schemas"].items():
        if not name.endswith("Request") and not name.endswith("In"):
            continue
        rows = [{"Campo": f"`{k}`", "Tipo": v.get("type") or " | ".join(x.get("type", "?") for x in v.get("anyOf", [])),
                 "Obligatorio": "sí" if k in sch.get("required", []) else "no", "Descripción": v.get("description", "")}
                for k, v in sch.get("properties", {}).items()]
        s += f"### {name}\n\n" + _md_table(rows, ["Campo", "Tipo", "Obligatorio", "Descripción"]) + "\n\n"
    s += """## Ejemplos

Windows (PowerShell) usa `curl.exe`; en Ubuntu, `curl`. Base local `http://127.0.0.1:8000`; en la EC2 `http://<IP>/api`.

```
curl "http://127.0.0.1:8000/health"
curl "http://127.0.0.1:8000/games?days=3"
curl "http://127.0.0.1:8000/players?name=jokic"
curl -X POST "http://127.0.0.1:8000/predict/game" -H "Content-Type: application/json" -d "{\\"game_id\\": \\"0022601212\\"}"
curl -X POST "http://127.0.0.1:8000/predict/probability" -H "Content-Type: application/json" -d "{\\"player_id\\": 203999, \\"stat\\": \\"PTS\\", \\"line\\": 24.5, \\"opponent_team_id\\": 1610612758, \\"is_home\\": true, \\"game_date\\": \\"2026-12-08\\"}"
```

Las predicciones son estimaciones con incertidumbre, no certezas ni recomendaciones de apuesta. No multiplicar
probabilidades de varias selecciones: están correlacionadas.
"""
    return s


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, fn in [("07_diccionario_de_datos.md", data_dictionary), ("11_evaluacion_de_modelos.md", evaluation),
                     ("15_documentacion_api.md", api_docs)]:
        (OUT / name).write_text(fn(), encoding="utf-8")
        print(f"Generado {OUT / name}")


if __name__ == "__main__":
    main()
