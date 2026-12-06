# 8. Diagrama de arquitectura

El diagrama completo (Mermaid y texto), la tabla de componentes, el modelo de datos y las decisiones de seguridad
están en [`architecture.md`](../../architecture.md), en la raíz del repositorio, como pide la estructura del
proyecto.

Resumen:

```
PC del usuario                                         AWS
┌──────────────────────────────┐   S3    ┌───────────────────────────────────────────────┐
│ NBA.com -> ETL -> modelos ->  │ ──────> │ EC2: nba-sync -> PostgreSQL + archivos         │
│ predicciones (scripts.daily)  │ upload  │      FastAPI :8000 <- Streamlit :8501 <- Nginx :80 │
└──────────────────────────────┘         └───────────────────────────────────────────────┘
                                                                     ^
                                                           navegador (HTTP :80)
```

Estructura del repositorio:

```
NBA-Predict-Analytics/
├── backend/            API: main.py, routes/, schemas/, services/, database/
├── frontend/           dashboard.py, api.py, ui.py, pickers.py, views/
├── etl/                extract.py, transform.py, features.py, load.py, schedule.py
├── models/             training/, evaluation/, probability.py, inference.py, saved/ (no versionado)
├── storage/            s3_client.py
├── scripts/            daily.py, doctor.py, sync_from_s3.py, build_docs.py, check_games.py
├── deploy/             setup_ec2.sh, update_code.sh, systemd/, nginx/
├── data/               raw/, processed/, features/, predictions/ (no versionado)
├── tests/              59 pruebas automáticas (pytest)
├── docs/               PROMPT_MAESTRO.md, DESPLIEGUE_EC2.md, ERRORES_COMUNES.md, academico/, img/
├── .streamlit/         config.toml (tema oscuro)
├── docker-compose.yml  PostgreSQL local
├── requirements.txt    versiones fijadas
├── .env.example        plantilla de configuración (sin secretos)
├── README.md
└── architecture.md
```

> En el prompt maestro se proponía una carpeta `config/`. La configuración quedó en `.env` (plantilla en
> `.env.example`) y en `.streamlit/config.toml`, así que esa carpeta no fue necesaria.
