"""
API REST de NBA Predict Analytics (FastAPI). Documentación interactiva en /docs (Swagger) y /redoc.

Ejecutar desde la raíz (Windows y Ubuntu):
    uvicorn backend.main:app --host 127.0.0.1 --port 8000          # agrega --reload al desarrollar

- GET: consultas a PostgreSQL (equipos, jugadores, próximos partidos, predicciones guardadas, métricas).
- POST /predict/...: predicción a pedido con los modelos joblib de models/saved y los datos de data/processed.
Si faltan modelos o datos, la API arranca igual y los POST responden 503 con el motivo.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Callable

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.deps import get_db
from backend.routes import catalog, games, model, predict, predictions
from backend.schemas.data import HealthOut
from backend.services.predictor import (NotFoundError, PredictionError, Predictor, PredictorHolder,
                                        disk_fingerprint)

log = logging.getLogger("api")

DESCRIPTION = """
Analítica y predicción de partidos y jugadores de la NBA con Machine Learning. **Proyecto educativo**: las
predicciones son estimaciones con incertidumbre, no certezas ni recomendaciones de apuesta. Sin dinero ni
apuestas reales. No se modelan lesiones ni bajas de último minuto.
"""


def create_app(load_predictor: Callable[[], Predictor] | None = Predictor.from_disk,
               watch_files: bool | None = None) -> FastAPI:
    """
    load_predictor: cómo cargar modelos y datos (None = sin predicción). watch_files: recargar cuando cambien en
    disco (por defecto, solo con la carga normal desde disco).
    """
    # == y no "is": cada acceso a un classmethod crea un objeto nuevo (Predictor.from_disk is ... da False)
    watch = (load_predictor == Predictor.from_disk) if watch_files is None else watch_files

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        def no_models():
            raise RuntimeError("La API se creó sin modelos.")
        app.state.predictor_holder = PredictorHolder(load_predictor or no_models,
                                                     fingerprint=disk_fingerprint if watch else None)
        yield

    app = FastAPI(title="NBA Predict Analytics API", version="1.0.0", description=DESCRIPTION, lifespan=lifespan)

    @app.exception_handler(NotFoundError)
    async def _not_found(_: Request, exc: NotFoundError):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(PredictionError)
    async def _unpredictable(_: Request, exc: PredictionError):
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(OperationalError)
    async def _db_down(_: Request, exc: OperationalError):
        log.error("Base de datos no disponible: %s", exc.orig)
        return JSONResponse(status_code=503, content={"detail": "Base de datos no disponible."})

    @app.exception_handler(SQLAlchemyError)
    async def _db_error(_: Request, exc: SQLAlchemyError):
        log.exception("Error de base de datos")
        return JSONResponse(status_code=500, content={"detail": "Error interno de base de datos."})

    @app.get("/health", response_model=HealthOut, tags=["estado"], summary="Estado de la API, la base y los modelos")
    def health(request: Request, db: Session = Depends(get_db)):
        try:
            db.execute(text("SELECT 1"))
            db_ok = True
        except SQLAlchemyError:
            db_ok = False
        holder = request.app.state.predictor_holder
        p = holder.get()
        info = p.info() if p else {}
        return HealthOut(status="ok" if db_ok and p else "degradado", database=db_ok, predictor=p is not None,
                         data_as_of=info.get("data_as_of"), season=info.get("season"),
                         models_loaded_at=holder.loaded_at, detail=holder.error)

    for r in (catalog.router, games.router, predictions.router, predict.router, model.router):
        app.include_router(r)
    return app


app = create_app()
