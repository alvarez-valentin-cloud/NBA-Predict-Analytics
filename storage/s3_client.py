"""
storage/s3_client.py
Utilidades mínimas de S3 con Boto3.

Uso (desde la raíz del proyecto):
    python -m storage.s3_client ensure              # crea el bucket y sus carpetas
    python -m storage.s3_client up data/raw raw     # sube una carpeta local al prefijo raw/
    python -m storage.s3_client down raw data/raw   # baja el prefijo raw/ a una carpeta local
    python -m storage.s3_client ls raw              # lista objetos
"""
from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path

import boto3
from botocore.exceptions import ClientError
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("s3")

BUCKET = os.getenv("S3_BUCKET")
REGION = os.getenv("AWS_REGION", "us-east-1")
PREFIXES = ["raw", "processed", "features", "models", "predictions"]


def _client():
    return boto3.client("s3", region_name=REGION)


def _bucket() -> str:
    if not BUCKET:
        raise SystemExit("Define S3_BUCKET en tu archivo .env")
    return BUCKET


def ensure_bucket() -> None:
    bucket, s3 = _bucket(), _client()
    try:
        s3.head_bucket(Bucket=bucket)
        log.info("El bucket %s ya existe y es tuyo", bucket)
        return
    except ClientError as exc:
        code = exc.response["Error"]["Code"]
        if code == "403":
            raise SystemExit(f"El nombre '{bucket}' ya lo usa otra cuenta. Cambia S3_BUCKET en .env")
        if code not in ("404", "NoSuchBucket", "NotFound"):
            raise

    kwargs = {"Bucket": bucket}
    if REGION != "us-east-1":
        kwargs["CreateBucketConfiguration"] = {"LocationConstraint": REGION}
    s3.create_bucket(**kwargs)
    s3.put_public_access_block(
        Bucket=bucket,
        PublicAccessBlockConfiguration={
            "BlockPublicAcls": True,
            "IgnorePublicAcls": True,
            "BlockPublicPolicy": True,
            "RestrictPublicBuckets": True,
        },
    )
    for prefix in PREFIXES:
        s3.put_object(Bucket=bucket, Key=f"{prefix}/")
    log.info("Bucket %s creado (privado) con carpetas %s", bucket, PREFIXES)


def _same_size_exists(s3, bucket: str, key: str, size: int) -> bool:
    try:
        return s3.head_object(Bucket=bucket, Key=key)["ContentLength"] == size
    except ClientError:
        return False


def upload_dir(local_dir: str, prefix: str, force: bool = False) -> None:
    bucket, s3 = _bucket(), _client()
    root = Path(local_dir)
    if not root.exists():
        raise SystemExit(f"No existe la carpeta {root}")
    uploaded = skipped = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        key = f"{prefix}/{path.relative_to(root).as_posix()}"
        if not force and _same_size_exists(s3, bucket, key, path.stat().st_size):
            skipped += 1
            continue
        s3.upload_file(str(path), bucket, key)
        uploaded += 1
        log.info("Subido %s", key)
    log.info("Listo: %d subidos, %d omitidos (ya estaban)", uploaded, skipped)


def download_prefix(prefix: str, local_dir: str) -> None:
    bucket, s3 = _bucket(), _client()
    count = 0
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=f"{prefix}/"):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if key.endswith("/"):
                continue
            target = Path(local_dir) / key[len(prefix) + 1:]
            target.parent.mkdir(parents=True, exist_ok=True)
            s3.download_file(bucket, key, str(target))
            count += 1
    log.info("Descargados %d archivos a %s", count, local_dir)


def list_prefix(prefix: str) -> None:
    bucket, s3 = _bucket(), _client()
    total = 0
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=f"{prefix}/"):
        for obj in page.get("Contents", []):
            total += obj["Size"]
            print(f"{obj['Size']:>12,}  {obj['Key']}")
    print(f"Total: {total / 1_048_576:.2f} MB")


def main() -> None:
    parser = argparse.ArgumentParser(description="Utilidades S3")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ensure")
    up = sub.add_parser("up")
    up.add_argument("local_dir")
    up.add_argument("prefix")
    up.add_argument("--force", action="store_true")
    down = sub.add_parser("down")
    down.add_argument("prefix")
    down.add_argument("local_dir")
    ls = sub.add_parser("ls")
    ls.add_argument("prefix")
    args = parser.parse_args()

    if args.cmd == "ensure":
        ensure_bucket()
    elif args.cmd == "up":
        upload_dir(args.local_dir, args.prefix, args.force)
    elif args.cmd == "down":
        download_prefix(args.prefix, args.local_dir)
    elif args.cmd == "ls":
        list_prefix(args.prefix)


if __name__ == "__main__":
    main()
