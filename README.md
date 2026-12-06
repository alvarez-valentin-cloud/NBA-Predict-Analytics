# NBA Predict Analytics

Plataforma web educativa de analítica y predicción de la NBA con Machine Learning. Hace cuatro cosas:

- predice partidos: probabilidad de victoria, margen, total y marcador estimado;
- proyecta puntos, rebotes, asistencias y PRA de cada jugador;
- calcula la probabilidad de superar cualquier línea;
- mide su propio desempeño en temporadas que el modelo nunca vio.

> **Uso educativo.** Las predicciones son estimaciones con incertidumbre, no certezas ni recomendaciones de
> apuesta. No hay dinero, apuestas reales ni enlaces a casas de apuestas. No se usan logos oficiales. Los datos
> provienen de NBA.com (`nba_api`) y están sujetos a sus términos de uso, por eso no se incluyen en el
> repositorio.

![Dashboard](docs/img/01_dashboard.png)

## Resultados en test (temporadas 2024-25 y 2025-26, nunca vistas)

| Modelo | Resultado | Referencia |
|---|---|---|
| Victoria local (regresión logística + Platt) | Accuracy 0.679 · ROC-AUC 0.730 · Brier 0.2086 | "Siempre local": 0.549 · Brier 0.2481 |
| Margen / total (Ridge) | MAE 11.20 / 15.11 | MAE del promedio: 12.85 / 18.01 |
| PTS · REB · AST · PRA (HistGradientBoosting) | R² 0.49 · 0.44 · 0.49 · 0.55 | RMSE de PTS 6.19 frente a 6.37 del promedio de los últimos 10 |
| Probabilidades de líneas (Binomial Negativa + recalibración) | Cobertura PIT del 80%: 0.79 a 0.81 | Meta: 0.80 |

Detalle y limitaciones en [`docs/academico/`](docs/academico/README.md).

## Tecnologías

- **Lenguaje y datos:** Python 3.12; pandas, NumPy y PyArrow.
- **Modelos:** scikit-learn y SciPy.
- **Fuente de datos:** `nba_api`.
- **Almacenamiento:** PostgreSQL (SQLAlchemy 2) y AWS S3 (boto3).
- **API:** FastAPI y Pydantic.
- **Dashboard:** Streamlit y Plotly.
- **Servidor:** Nginx y systemd en AWS EC2.
- **Pruebas:** pytest (59).

## Inicio rápido (PC)

Windows (PowerShell):

```
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Ubuntu:

```
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Después, en ambos sistemas:

```
docker compose up -d                                    # PostgreSQL local
python -m backend.database.loader --create --full       # requiere datos en data/ (ver el manual de instalación)
uvicorn backend.main:app --host 127.0.0.1 --port 8000   # API: http://127.0.0.1:8000/docs
streamlit run frontend/dashboard.py                     # dashboard: http://127.0.0.1:8501
```

Manual completo: [`docs/academico/13_manual_de_instalacion.md`](docs/academico/13_manual_de_instalacion.md).

## Operación

| Tarea | Comando |
|---|---|
| Rutina diaria (descarga, ETL, calendario, predicciones, base) | `python -m scripts.daily` |
| La misma rutina, subiendo a S3 para la EC2 | `python -m scripts.daily --upload` |
| Diagnóstico del entorno | `python -m scripts.doctor` |
| Pruebas | `python -m pytest -q` |
| Reentrenar | `python -m models.training.train_games` y `python -m models.training.train_players` |
| Regenerar la documentación con cifras | `python -m scripts.build_docs` |
| Despliegue en EC2 | [`docs/DESPLIEGUE_EC2.md`](docs/DESPLIEGUE_EC2.md) |
| Problemas frecuentes | [`docs/ERRORES_COMUNES.md`](docs/ERRORES_COMUNES.md) |

## Dónde está cada cosa

| Qué | Dónde |
|---|---|
| Código de extracción y ETL | `etl/` |
| Entrenamiento, probabilidades y evaluación | `models/training/`, `models/probability.py`, `models/evaluation/` |
| Predicciones diarias | `models/inference.py` -> `data/predictions/<fecha>/` y `data/predictions/latest/` |
| API | `backend/` (`main.py`, `routes/`, `schemas/`, `services/`, `database/`) |
| Dashboard | `frontend/` (`dashboard.py`, `views/`) |
| Scripts de operación | `scripts/` |
| Despliegue | `deploy/` (instalador, systemd, Nginx) |
| Pruebas | `tests/` |
| Documentación | `docs/` (académica en `docs/academico/`, capturas en `docs/img/`) |
| Datos y modelos (no van a Git) | `data/`, `models/saved/` en el PC; copia en S3 |
| Arquitectura | [`architecture.md`](architecture.md) |

## Estructura

```
backend/   frontend/   etl/   models/   storage/   scripts/   deploy/   tests/   docs/
data/ (no versionado)   models/saved/ (no versionado)   .env (no versionado; plantilla en .env.example)
```
