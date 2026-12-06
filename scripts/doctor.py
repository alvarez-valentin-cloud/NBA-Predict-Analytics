"""
Diagnóstico del entorno: dice qué falta o está desactualizado y cómo arreglarlo. No modifica nada.
No muestra valores de variables de entorno ni credenciales (solo si están definidas).

Uso (Windows y Ubuntu):  python -m scripts.doctor          (agrega --api http://IP:8000 para otra API)
"""
from __future__ import annotations

import argparse
import importlib.metadata as md
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

OK, WARN, FAIL = "OK  ", "AVISO", "FALLA"
results: list[tuple[str, str, str]] = []


def check(status: str, what: str, fix: str = "") -> None:
    results.append((status, what, fix))


def python_and_packages() -> None:
    v = sys.version_info
    check(OK if v >= (3, 10) else FAIL, f"Python {v.major}.{v.minor}.{v.micro}", "Se requiere Python 3.10 o superior")
    req = Path("requirements.txt")
    if not req.exists():
        check(FAIL, "No existe requirements.txt")
        return
    bad = []
    for line in req.read_text(encoding="utf-8-sig").splitlines():
        m = re.match(r"^\s*([A-Za-z0-9_.\-]+)(\[[^\]]+\])?==([^\s#]+)", line)
        if not m:
            continue
        name, want = m.group(1), m.group(3)
        try:
            have = md.version(name)
        except md.PackageNotFoundError:
            bad.append(f"{name} (no instalado)")
            continue
        if have != want:
            bad.append(f"{name} {have} (se pide {want})")
    check(OK if not bad else WARN, "Paquetes de requirements.txt" + (": " + ", ".join(bad) if bad else ""),
          "python -m pip install -r requirements.txt")


def models_and_data(max_age_days: int) -> None:
    import pandas as pd

    saved = Path("models/saved")
    for f in ["game_model.joblib", "player_models.joblib", "metrics_games.json", "metrics_players.json",
              "test_predictions_games.parquet", "test_predictions_players.parquet"]:
        if not (saved / f).exists():
            check(FAIL, f"Falta models/saved/{f}",
                  "Entrena (python -m models.training.train_games / train_players) o descarga de S3 "
                  "(python -m storage.s3_client down models models/saved)")
    metrics = saved / "metrics_players.json"
    if metrics.exists():
        trained_with = json.loads(metrics.read_text(encoding="utf-8")).get("sklearn")
        have = md.version("scikit-learn")
        check(OK if trained_with == have else FAIL,
              f"scikit-learn {have} (modelos entrenados con {trained_with})",
              "Instala la misma versión que se usó al entrenar: los joblib pueden fallar o predecir distinto")

    proc = Path("data/processed/team_games.parquet")
    if not proc.exists():
        check(FAIL, "Falta data/processed/", "python -m etl.extract ; python -m etl.load (o bajar de S3)")
    else:
        last = pd.read_parquet(proc, columns=["GAME_DATE"])["GAME_DATE"].max().date()
        age = (date.today() - last).days
        check(OK if age <= max_age_days else WARN, f"Datos procesados hasta {last} (hace {age} días)",
              "python -m scripts.daily (en el PC; la NBA API no responde desde AWS)")
    sched = sorted(Path("data/raw/schedule").glob("schedule_*.parquet"))
    if not sched:
        check(WARN, "Sin calendario en data/raw/schedule/", "python -m etl.schedule")
    else:
        extracted = pd.read_parquet(sched[-1], columns=["EXTRACTED_AT"])["EXTRACTED_AT"].max()
        check(OK, f"Calendario {sched[-1].name} (extraído {str(extracted)[:10]})")
    latest = Path("data/predictions/latest/meta.json")
    if not latest.exists():
        check(WARN, "Sin predicciones en data/predictions/latest/", "python -m models.inference")
    else:
        meta = json.loads(latest.read_text(encoding="utf-8"))
        check(OK, f"Últimas predicciones: generadas {meta['generated_at'][:16]} UTC, {meta['n_games']} partidos, "
                  f"datos hasta {meta['data_as_of']}")
        if meta.get("stale_games_missing_in_data"):
            check(WARN, f"{meta['stale_games_missing_in_data']} partidos ya jugados faltaban en los datos al predecir",
                  "python -m scripts.daily")


def environment() -> None:
    from dotenv import load_dotenv
    load_dotenv()
    check(OK if Path(".env").exists() else WARN, ".env " + ("existe" if Path(".env").exists() else "no existe"),
          "Copia .env.example como .env y llénalo")
    for var, needed_for in [("S3_BUCKET", "subir o bajar de S3")]:
        check(OK if os.getenv(var) else WARN, f"{var} {'definida' if os.getenv(var) else 'no definida'}",
              f"Necesaria para {needed_for}")
    # solo se averigua DE DÓNDE vendrían (archivo, variables o rol de la instancia); nunca se leen ni muestran
    try:
        import boto3
        creds = boto3.Session().get_credentials()
        source = getattr(creds, "method", None) if creds else None
    except Exception:
        source = None
    labels = {"iam-role": "rol de la instancia (EC2)", "shared-credentials-file": "~/.aws/credentials",
              "env": "variables de entorno"}
    check(OK if source else WARN,
          "Credenciales de AWS: " + (labels.get(source, source) if source else "no encontradas"),
          "En el Learner Lab se renuevan en cada sesión (AWS Details -> AWS CLI); en EC2 usa el rol LabInstanceProfile")


def database() -> None:
    try:
        from sqlalchemy import inspect, text

        from backend.database.models import Base
        from backend.database.session import make_engine, safe_url
        engine = make_engine()
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
            missing = [t for t in Base.metadata.tables if not inspect(engine).has_table(t)]
            if missing:
                check(FAIL, f"Faltan tablas: {', '.join(missing)}", "python -m backend.database.loader --create")
                return
            last_game = c.execute(text("SELECT max(g.game_date) FROM games g JOIN team_game_stats t "
                                       "ON t.game_id = g.game_id")).scalar()
            runs = c.execute(text("SELECT count(*), max(generated_at) FROM prediction_runs")).one()
        check(OK, f"PostgreSQL ({safe_url()}): estadísticas hasta {last_game}, {runs[0]} corridas de predicción")
    except Exception as exc:
        check(FAIL, f"PostgreSQL no disponible ({type(exc).__name__})",
              "docker compose up -d (local) o sudo systemctl start postgresql (EC2); revisa DATABASE_URL. "
              "En Windows usa 127.0.0.1, no localhost")


def api(url: str) -> None:
    import requests
    try:
        h = requests.get(f"{url}/health", timeout=10).json()
    except Exception:
        check(WARN, f"API no responde en {url}", "uvicorn backend.main:app --host 127.0.0.1 --port 8000")
        return
    status = OK if h.get("status") == "ok" else WARN
    check(status, f"API {url}: {h.get('status')} (base {h.get('database')}, modelos {h.get('predictor')}, datos "
                  f"hasta {h.get('data_as_of')})", h.get("detail") or "")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Diagnóstico del entorno de NBA Predict Analytics")
    ap.add_argument("--api", default=os.getenv("API_URL", "http://127.0.0.1:8000"))
    ap.add_argument("--max-age-days", type=int, default=3, help="Antigüedad aceptable de los datos")
    args = ap.parse_args(argv)
    for fn in (python_and_packages, lambda: models_and_data(args.max_age_days), environment, database,
               lambda: api(args.api.rstrip("/"))):
        try:
            fn()
        except Exception as exc:  # un chequeo roto no debe impedir los demás
            check(FAIL, f"Error al revisar: {type(exc).__name__}: {exc}")
    for status, what, fix in results:
        print(f"[{status}] {what}" + (f"\n         -> {fix}" if fix and status != OK else ""))
    fails = sum(s == FAIL for s, _, _ in results)
    warns = sum(s == WARN for s, _, _ in results)
    print(f"\n{fails} fallas, {warns} avisos.")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
