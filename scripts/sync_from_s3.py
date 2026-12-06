"""
Sincronización en la EC2 (Fase 9): baja de S3 lo que generó el PC y actualiza PostgreSQL.

La NBA API no responde desde AWS, así que la EC2 no extrae ni entrena: solo sirve lo que el PC sube con
`python -m scripts.daily --upload`. Este script lo ejecuta el temporizador systemd `nba-sync.timer`.

  S3 models/        -> models/saved/        (modelos y métricas)
  S3 processed/     -> data/processed/      (historial que usa la API para predecir)
  S3 raw/static/    -> data/raw/static/     (jugadores, para la base)
  S3 raw/schedule/  -> data/raw/schedule/   (calendarios)
  S3 predictions/   -> data/predictions/    (corridas diarias)
  y después: python -m backend.database.loader  (incremental)

Solo descarga archivos que cambiaron (MD5 frente al ETag de S3; con subidas multiparte, por tamaño y fecha):
así la API no recarga modelos sin motivo. La API detecta los archivos nuevos sola (revisa cada 30 s).

Uso:  python -m scripts.sync_from_s3            # sincroniza y carga la base
      python -m scripts.sync_from_s3 --no-db    # solo archivos
      python -m scripts.sync_from_s3 --dry-run  # dice qué bajaría, sin bajar nada
"""
from __future__ import annotations

import argparse
import hashlib
import logging
import os
import subprocess
import sys
from pathlib import Path

log = logging.getLogger("sync")

MAPPING = [("models", "models/saved"), ("processed", "data/processed"), ("raw/static", "data/raw/static"),
           ("raw/schedule", "data/raw/schedule"), ("predictions", "data/predictions")]


def _md5(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def needs_download(obj: dict, target: Path) -> bool:
    """obj: entrada de list_objects_v2 (Key, Size, ETag, LastModified)."""
    if not target.exists() or target.stat().st_size != obj["Size"]:
        return True
    etag = obj["ETag"].strip('"')
    if "-" in etag:  # multiparte: el ETag no es un MD5; se compara la fecha
        return target.stat().st_mtime < obj["LastModified"].timestamp()
    return _md5(target) != etag


def sync_prefix(s3, bucket: str, prefix: str, local_dir: Path, dry_run: bool = False) -> tuple[int, int]:
    downloaded = unchanged = 0
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=f"{prefix}/"):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if key.endswith("/"):
                continue
            target = local_dir / key[len(prefix) + 1:]
            if not needs_download(obj, target):
                unchanged += 1
                continue
            downloaded += 1
            if dry_run:
                log.info("Bajaría %s", key)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(target.name + ".part")   # escritura atómica: la API nunca lee a medias
            s3.download_file(bucket, key, str(tmp))
            os.replace(tmp, target)
            log.info("Bajado %s", key)
    return downloaded, unchanged


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    ap = argparse.ArgumentParser(description="Baja de S3 modelos, datos y predicciones; actualiza la base")
    ap.add_argument("--no-db", action="store_true", help="No ejecutar el cargador de la base")
    ap.add_argument("--dry-run", action="store_true", help="Solo mostrar qué se bajaría")
    args = ap.parse_args(argv)

    from storage.s3_client import _bucket, _client
    s3, bucket = _client(), _bucket()
    total = 0
    for prefix, local in MAPPING:
        down, same = sync_prefix(s3, bucket, prefix, Path(local), args.dry_run)
        total += down
        log.info("%-13s %3d bajados, %3d sin cambios", prefix, down, same)
    if args.dry_run or args.no_db:
        return 0
    if total == 0:
        log.info("Sin cambios en S3: la base no se toca")
        return 0
    return subprocess.call([sys.executable, "-m", "backend.database.loader"])


if __name__ == "__main__":
    sys.exit(main())
