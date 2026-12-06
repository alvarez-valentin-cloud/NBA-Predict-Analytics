# Arquitectura de NBA Predict Analytics

## Diagrama general

```mermaid
flowchart LR
    subgraph PC["PC del usuario (Windows / Ubuntu)"]
        NBA[("NBA.com<br/>nba_api")] --> EX["etl/extract.py<br/>data/raw"]
        EX --> TR["etl/transform.py<br/>etl/features.py<br/>data/processed, data/features"]
        SCH["etl/schedule.py<br/>calendario"] --> INF
        TR --> TRAIN["models/training<br/>models/saved/*.joblib"]
        TR --> INF["models/inference.py<br/>data/predictions/&lt;fecha&gt;"]
        TRAIN --> INF
        DAILY{{"scripts/daily.py<br/>rutina diaria"}} -.orquesta.-> EX & TR & SCH & INF
    end
    subgraph AWS["AWS (Learner Lab, us-east-1)"]
        S3[("S3<br/>models/ processed/ raw/ predictions/")]
        subgraph EC2["EC2 (Ubuntu, rol LabInstanceProfile)"]
            SYNC["nba-sync.timer<br/>scripts/sync_from_s3.py"] --> PG[("PostgreSQL<br/>nba_analytics")]
            SYNC --> FILES["models/saved, data/"]
            API["FastAPI (uvicorn)<br/>127.0.0.1:8000"] --> PG
            API --> FILES
            ST["Streamlit<br/>127.0.0.1:8501"] --> API
            NGX["Nginx :80<br/>/ → Streamlit<br/>/api/ → FastAPI"] --> ST & API
        end
    end
    DAILY -- "--upload" --> S3
    S3 --> SYNC
    U(["Navegador"]) -- HTTP :80 --> NGX
```

Versión en texto, por si el visor no muestra Mermaid:

```
PC: NBA.com -> extract -> transform/features -> entrenamiento -> inferencia diaria ─┐ (scripts/daily.py --upload)
                                                                                     v
AWS: S3 (models/, processed/, raw/, predictions/) ──> EC2: nba-sync -> archivos + PostgreSQL
                                                          FastAPI (8000) <- Streamlit (8501) <- Nginx (:80) <- navegador
```

## Por qué está dividida así

`stats.nba.com` rechaza las conexiones desde IPs de nube (AWS, GCP, Azure). Por eso la extracción, el ETL, el
entrenamiento y las predicciones se ejecutan en el PC. La EC2 solo **sirve** lo que el PC publica en S3 (patrón
*snapshot*). Esto además mantiene la EC2 pequeña y barata.

## Componentes

| Capa | Módulo | Responsabilidad |
|---|---|---|
| Extracción | `etl/extract.py`, `etl/schedule.py` | Descargar registros de juego de equipos y jugadores, y el calendario (`nba_api`) |
| Transformación | `etl/transform.py`, `etl/features.py`, `etl/load.py` | Limpieza, validación, variables sin fuga y partición temporal |
| Modelos | `models/training/`, `models/probability.py`, `models/evaluation/` | Comparación, selección, calibración, distribuciones y métricas |
| Inferencia | `models/inference.py` | Predicciones de los próximos partidos con las mismas funciones del ETL |
| Almacenamiento | `storage/s3_client.py`, `backend/database/` | S3 para archivos; PostgreSQL como Data Warehouse (carga idempotente) |
| API | `backend/main.py`, `routes/`, `schemas/`, `services/` | REST con FastAPI y Pydantic; predicción a pedido; recarga en caliente |
| Interfaz | `frontend/` | Dashboard en Streamlit y Plotly que solo consume la API |
| Operación | `scripts/daily.py`, `scripts/doctor.py`, `scripts/sync_from_s3.py` | Rutina diaria, diagnóstico y sincronización en la EC2 |
| Despliegue | `deploy/` | Instalador, unidades systemd y configuración de Nginx |

## Modelo de datos (PostgreSQL)

```
teams ──< games >── teams                 model_registry ──< evaluations
  │         │                                   │
  │         ├──< team_game_stats                └──< prediction_runs ──< game_predictions >── games
  │         └──< player_game_stats >── players                        └─< player_predictions >── players
```

- **Dimensiones:** `teams`, `players`, `games` y `model_registry`.
- **Hechos:** `team_game_stats`, `player_game_stats`, `game_predictions`, `player_predictions` y `evaluations`.

Detalle de columnas en `docs/academico/07_diccionario_de_datos.md`.

## Seguridad y costos

- Los puertos 8000, 8501 y 5432 escuchan solo en 127.0.0.1. Desde fuera solo se publica Nginx (80) y SSH (22).
- No hay llaves de AWS en la EC2: se usa el rol de la instancia. `.env` tiene permisos 600 y nunca se versiona.
- Nginx limita `/api/predict/` a 5 peticiones por segundo por IP.
- Se usa una sola EC2 más S3, sin RDS, SageMaker ni servicios administrados. Costo y apagado en
  `docs/DESPLIEGUE_EC2.md`.
