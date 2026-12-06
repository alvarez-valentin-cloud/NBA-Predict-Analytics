"""
Cliente de la API (FastAPI). El dashboard no lee la base ni los modelos: todo pasa por la API.
URL en la variable de entorno API_URL (por defecto http://127.0.0.1:8000).
"""
from __future__ import annotations

import json
import os

import requests
import streamlit as st

API_URL = os.getenv("API_URL", "http://127.0.0.1:8000").rstrip("/")
TIMEOUT = 60


class ApiError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def _detail(resp: requests.Response) -> str:
    try:
        detail = resp.json().get("detail")
    except ValueError:
        return f"Error {resp.status_code}"
    if isinstance(detail, list):  # errores de validación de Pydantic
        return "; ".join(str(d.get("msg", d)).removeprefix("Value error, ") for d in detail)
    return str(detail)


def _request(method: str, path: str, params: dict | None = None, body: dict | None = None):
    try:
        resp = requests.request(method, f"{API_URL}{path}", params=params, json=body, timeout=TIMEOUT)
    except requests.RequestException:
        raise ApiError(f"No se pudo conectar con la API en {API_URL}. ¿Está encendida? "
                       "(uvicorn backend.main:app --host 127.0.0.1 --port 8000)")
    if resp.status_code >= 400:
        raise ApiError(_detail(resp), resp.status_code)
    return resp.json()


@st.cache_data(ttl=300, show_spinner=False)
def get(path: str, **params):
    return _request("GET", path, params={k: v for k, v in params.items() if v is not None})


@st.cache_data(ttl=300, show_spinner=False)
def _post_cached(path: str, body_json: str):
    return _request("POST", path, body=json.loads(body_json))


def post(path: str, body: dict):
    """POST con caché por contenido (las predicciones de una misma petición no cambian en 5 minutos)."""
    return _post_cached(path, json.dumps({k: v for k, v in body.items() if v is not None}, sort_keys=True,
                                         default=str))
