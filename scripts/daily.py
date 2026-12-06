"""
Rutina diaria completa en el PC (la NBA API no responde desde AWS). Ejecuta en orden y se detiene en el primer error:

  1. extract    python -m etl.extract --start-year <temporada actual>   (descarga lo nuevo de NBA.com)
  2. etl        python -m etl.load                                      (processed + features)
  3. schedule   python -m etl.schedule                                  (calendario)
  4. predict    python -m models.inference --days N                     (data/predictions/<fecha>/ y latest/)
  5. database   python -m backend.database.loader                       (PostgreSQL, incremental + evaluación live)
  6. upload     (solo con --upload) sube a S3 lo que necesita la EC2: models/, processed/, raw/static/,
                raw/schedule/ y predictions/ (~13 MB). La EC2 lo baja con scripts/sync_from_s3.py

La API recarga sola los modelos y datos nuevos (revisa los archivos cada 30 s); el dashboard refresca cada 5 min.

Uso (Windows y Ubuntu, desde la raíz con el .venv activo):
    python -m scripts.daily                    # todo menos subir a S3
    python -m scripts.daily --upload           # además sube a S3 (credenciales vigentes del Learner Lab)
    python -m scripts.daily --skip extract     # p. ej. sin red: reusar lo ya descargado
    python -m scripts.daily --only predict,database
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from datetime import date

STEPS = ["extract", "etl", "schedule", "predict", "database", "upload"]


def season_start_year(today: date | None = None) -> int:
    """La temporada NBA empieza en octubre: de octubre a diciembre es el año actual; antes, el anterior."""
    today = today or date.today()
    return today.year if today.month >= 10 else today.year - 1


def commands(days: int, upload: bool, today: date | None = None) -> dict[str, list[list[str]]]:
    py = [sys.executable, "-m"]
    cmds = {
        "extract": [py + ["etl.extract", "--start-year", str(season_start_year(today))]],
        "etl": [py + ["etl.load"]],
        "schedule": [py + ["etl.schedule"]],
        "predict": [py + ["models.inference", "--days", str(days)]],
        "database": [py + ["backend.database.loader"]],
        # --force: el atajo "mismo tamaño = ya subido" puede saltarse un archivo nuevo del mismo tamaño
        "upload": [py + ["storage.s3_client", "up", "models/saved", "models", "--force"],
                   py + ["storage.s3_client", "up", "data/processed", "processed", "--force"],
                   py + ["storage.s3_client", "up", "data/raw/static", "raw/static", "--force"],
                   py + ["storage.s3_client", "up", "data/raw/schedule", "raw/schedule", "--force"],
                   py + ["storage.s3_client", "up", "data/predictions", "predictions", "--force"]],
    }
    if not upload:
        cmds.pop("upload")
    return cmds


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Rutina diaria: datos -> predicciones -> base de datos")
    ap.add_argument("--days", type=int, default=3, help="Horizonte de predicción en días")
    ap.add_argument("--upload", action="store_true", help="Subir resultados a S3 al final")
    ap.add_argument("--skip", default="", help=f"Pasos a omitir, separados por coma ({','.join(STEPS)})")
    ap.add_argument("--only", default="", help="Solo estos pasos, separados por coma")
    args = ap.parse_args(argv)

    cmds = commands(args.days, args.upload)
    chosen = [s.strip() for s in args.only.split(",") if s.strip()] or list(cmds)
    skip = {s.strip() for s in args.skip.split(",") if s.strip()}
    unknown = (set(chosen) | skip) - set(STEPS)
    if unknown:
        ap.error(f"Pasos desconocidos: {', '.join(sorted(unknown))}. Opciones: {', '.join(STEPS)}")
    if "upload" in chosen and "upload" not in cmds:
        ap.error("Para el paso upload usa --upload")
    steps = [s for s in STEPS if s in chosen and s not in skip and s in cmds]

    summary = []
    for step in steps:
        t0 = time.time()
        print(f"\n=== {step} ===", flush=True)
        for cmd in cmds[step]:
            code = subprocess.call(cmd)
            if code != 0:
                summary.append((step, "FALLÓ", time.time() - t0))
                _print_summary(summary)
                print(f"\nSe detuvo en '{step}' (código {code}). Comando: {' '.join(cmd[1:])}")
                print("Revisa docs/ERRORES_COMUNES.md. Para continuar después: "
                      f"python -m scripts.daily --only {','.join(steps[steps.index(step):])}")
                return code
        summary.append((step, "ok", time.time() - t0))
    _print_summary(summary)
    return 0


def _print_summary(summary) -> None:
    print("\nResumen de la rutina diaria:")
    for step, status, secs in summary:
        print(f"  {step:<9} {status:<6} {secs:6.1f} s")


if __name__ == "__main__":
    sys.exit(main())
