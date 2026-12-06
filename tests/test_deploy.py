"""Fase 9: sincronización desde S3 (sin red: cliente falso) y coherencia de los archivos de despliegue."""
import hashlib
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from scripts import sync_from_s3 as sync

ROOT = Path(__file__).resolve().parents[1]


class FakeS3:
    def __init__(self, objects: dict[str, bytes], when: datetime):
        self.objects, self.when, self.downloads = objects, when, []

    def get_paginator(self, _):
        fake = self

        class P:
            def paginate(self, Bucket, Prefix):
                yield {"Contents": [{"Key": k, "Size": len(v), "ETag": f'"{hashlib.md5(v).hexdigest()}"',
                                     "LastModified": fake.when} for k, v in fake.objects.items()
                                    if k.startswith(Prefix)]}
        return P()

    def download_file(self, bucket, key, dest):
        self.downloads.append(key)
        Path(dest).write_bytes(self.objects[key])


def test_sync_downloads_only_changed_files(tmp_path):
    s3 = FakeS3({"models/a.joblib": b"modelo-1", "models/sub/b.json": b"{}"}, datetime.now(timezone.utc))
    assert sync.sync_prefix(s3, "b", "models", tmp_path) == (2, 0)
    assert (tmp_path / "sub" / "b.json").read_bytes() == b"{}"
    assert not list(tmp_path.rglob("*.part"))                  # escritura atómica sin restos
    s3.downloads.clear()
    assert sync.sync_prefix(s3, "b", "models", tmp_path) == (0, 2)   # sin cambios: nada que bajar
    s3.objects["models/a.joblib"] = b"modelo-2"                 # mismo tamaño, contenido distinto
    assert sync.sync_prefix(s3, "b", "models", tmp_path) == (1, 1)
    assert s3.downloads == ["models/a.joblib"]
    assert (tmp_path / "a.joblib").read_bytes() == b"modelo-2"
    assert sync.sync_prefix(s3, "b", "models", tmp_path / "x", dry_run=True) == (2, 0)
    assert not (tmp_path / "x").exists()


def test_multipart_etag_uses_date(tmp_path):
    f = tmp_path / "big.parquet"
    f.write_bytes(b"x" * 10)
    obj = {"Size": 10, "ETag": '"abc-3"', "LastModified": datetime.now(timezone.utc) + timedelta(hours=1)}
    assert sync.needs_download(obj, f)                          # S3 más nuevo que el archivo local
    obj["LastModified"] = datetime.now(timezone.utc) - timedelta(hours=1)
    assert not sync.needs_download(obj, f)


def test_deploy_files_are_consistent():
    units = {p.name: p.read_text(encoding="utf-8") for p in (ROOT / "deploy" / "systemd").iterdir()}
    nginx = (ROOT / "deploy" / "nginx" / "nba.conf").read_text(encoding="utf-8")
    setup = (ROOT / "deploy" / "setup_ec2.sh").read_text(encoding="utf-8")
    # los servicios solo escuchan en 127.0.0.1 y Nginx apunta a esos mismos puertos
    assert "--host 127.0.0.1 --port 8000 --root-path /api" in units["nba-api.service"]
    assert "--server.address 127.0.0.1 --server.port 8501" in units["nba-dashboard.service"]
    assert "proxy_pass http://127.0.0.1:8000/;" in nginx and "proxy_pass http://127.0.0.1:8501;" in nginx
    assert "proxy_set_header Upgrade" in nginx                   # WebSocket de Streamlit
    assert "scripts.sync_from_s3" in units["nba-sync.service"]
    for name in units:                                           # el instalador copia todas las unidades
        assert name in setup
    # LF obligatorio en scripts de bash (con CRLF fallan en Linux)
    for sh in (ROOT / "deploy").glob("*.sh"):
        assert b"\r\n" not in sh.read_bytes(), sh
    # nada de secretos en los archivos de despliegue
    for p in (ROOT / "deploy").rglob("*"):
        if p.is_file():
            assert not re.search(r"AKIA[0-9A-Z]{16}|aws_secret_access_key|BEGIN RSA", p.read_text(encoding="utf-8"))
