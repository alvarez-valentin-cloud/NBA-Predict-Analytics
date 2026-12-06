"""
Conexión a la base de datos.

La URL sale de DATABASE_URL (en .env, fuera de Git). Si no existe, se arma con POSTGRES_USER, POSTGRES_PASSWORD,
POSTGRES_HOST, POSTGRES_PORT y POSTGRES_DB, con los mismos valores por defecto que docker-compose.yml
(solo desarrollo local). Formato: postgresql+psycopg://usuario:contraseña@host:5432/base
"""
from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager

from dotenv import load_dotenv
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

load_dotenv()


def database_url() -> str:
    url = os.getenv("DATABASE_URL")
    if url:
        return url
    user = os.getenv("POSTGRES_USER", "nba")
    pwd = os.getenv("POSTGRES_PASSWORD", "nba_local")
    # 127.0.0.1 y no "localhost": en Windows "localhost" prueba IPv6 primero y tarda ~2 min en caer a IPv4
    host = os.getenv("POSTGRES_HOST", "127.0.0.1")
    port = os.getenv("POSTGRES_PORT", "5432")
    db = os.getenv("POSTGRES_DB", "nba_analytics")
    return f"postgresql+psycopg://{user}:{pwd}@{host}:{port}/{db}"


def safe_url(url: str | None = None) -> str:
    """URL sin contraseña, para mensajes y logs."""
    return make_url(url or database_url()).render_as_string(hide_password=True)


def make_engine(url: str | None = None, echo: bool = False) -> Engine:
    url = url or database_url()
    engine = create_engine(url, echo=echo, pool_pre_ping=True, future=True)
    if engine.dialect.name == "sqlite":  # pruebas: SQLite no valida llaves foráneas si no se pide
        @event.listens_for(engine, "connect")
        def _fk_on(dbapi_conn, _):
            dbapi_conn.execute("PRAGMA foreign_keys=ON")
    return engine


_engine: Engine | None = None
_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    global _engine, _factory
    if _engine is None:
        _engine = make_engine()
        _factory = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


@contextmanager
def session_scope(engine: Engine | None = None) -> Iterator[Session]:
    """Sesión con commit al salir y rollback si hay error."""
    if engine is None:
        get_engine()
        factory = _factory
    else:
        factory = sessionmaker(bind=engine, expire_on_commit=False)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_session() -> Iterator[Session]:
    """Dependencia para FastAPI (Fase 6): `Depends(get_session)`."""
    with session_scope() as s:
        yield s
