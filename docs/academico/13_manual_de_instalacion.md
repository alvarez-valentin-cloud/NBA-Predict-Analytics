# 13. Manual de instalación

Cubre dos escenarios:

- **A. PC de desarrollo** (Windows o Ubuntu): extracción, entrenamiento, predicciones y prueba local completa.
- **B. Servidor en AWS EC2:** solo sirve la aplicación. Guía detallada en
  [`docs/DESPLIEGUE_EC2.md`](../DESPLIEGUE_EC2.md).

## Requisitos

| Componente | Versión | Para qué |
|---|---|---|
| Python | 3.12 | Todo el proyecto (las versiones exactas están en `requirements.txt`) |
| Git | cualquiera reciente | Obtener y versionar el código |
| Docker Desktop (Windows) o Docker (Ubuntu) | cualquiera reciente | PostgreSQL local con `docker compose` |
| Visual Studio Code | opcional | Editar y explorar el proyecto |
| Cuenta de AWS Academy | opcional | Solo para S3 y EC2 |

## A. Instalación en el PC

### 1. Obtener el código

```
git clone <url-del-repositorio> NBA-Predict-Analytics
cd NBA-Predict-Analytics
```

### 2. Entorno virtual y dependencias

| Paso | Windows (PowerShell) | Ubuntu |
|---|---|---|
| Crear el entorno | `py -3.12 -m venv .venv` | `python3.12 -m venv .venv` |
| Activarlo | `.\.venv\Scripts\Activate.ps1` | `source .venv/bin/activate` |
| Instalar dependencias | `python -m pip install -r requirements.txt` | `python -m pip install -r requirements.txt` |

Si PowerShell bloquea la activación, ejecuta una vez:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

### 3. Configuración

1. Copia `.env.example` como `.env`:
   - Windows: `Copy-Item .env.example .env`
   - Ubuntu: `cp .env.example .env`
2. Llena `S3_BUCKET` si vas a usar S3. Los valores de PostgreSQL por defecto sirven tal cual para el entorno
   local.
3. **Credenciales de AWS, solo para usar S3 desde el PC.** En el Learner Lab: *Start Lab* → *AWS Details* →
   *AWS CLI: Show*. Copia ese bloque en el archivo de credenciales:
   - Windows: `C:\Users\<usuario>\.aws\credentials`
   - Ubuntu: `~/.aws/credentials`

   Las credenciales caducan con cada sesión (unas 4 h), así que hay que renovarlas al iniciar cada sesión. Nunca
   las pongas en `.env` ni en Git.

### 4. Base de datos local

```
docker compose up -d
python -m backend.database.loader --create --full
```

PostgreSQL 16 queda en `127.0.0.1:5432`. En Windows usa `127.0.0.1`, no `localhost`: `localhost` intenta
primero IPv6 y tarda unos 2 minutos en conectar.

### 5. Datos y modelos

Elige una opción:

- **Bajarlos de S3** (rápido; requiere credenciales):

  ```
  python -m storage.s3_client down processed data/processed
  python -m storage.s3_client down raw/static data/raw/static
  python -m storage.s3_client down raw/schedule data/raw/schedule
  python -m storage.s3_client down models models/saved
  ```

- **Generarlos desde cero** (la descarga completa tarda; el entrenamiento de jugadores toma varios minutos):

  ```
  python -m etl.extract                    # 2015-16 a la fecha
  python -m etl.schedule --season 2024-25,2025-26,2026-27   # antes de etl.load: da el local en sedes neutrales
  python -m etl.load
  python -m models.training.train_games
  python -m models.training.train_players
  ```

### 6. Ejecutar

Usa una terminal por servicio, con el `.venv` activo en cada una:

```
python -m scripts.daily                                       # datos del día, predicciones y base
uvicorn backend.main:app --host 127.0.0.1 --port 8000         # API -> http://127.0.0.1:8000/docs
streamlit run frontend/dashboard.py                           # dashboard -> http://127.0.0.1:8501
```

### 7. Verificar

```
python -m scripts.doctor          # diagnóstico: versiones, archivos, base y API
python -m pytest -q               # 59 pruebas
```

## B. Instalación en AWS EC2

En resumen:

1. Sube los datos desde el PC: `python -m scripts.daily --upload`.
2. Copia el código a la instancia y ejecuta el instalador:

   ```
   bash ~/nba-predict/deploy/setup_ec2.sh <bucket> us-east-1
   ```

El instalador hace todo lo demás: PostgreSQL, Nginx, Python 3.12, servicios systemd y la sincronización con
S3. Los pasos completos, los costos y cómo apagar la instancia están en
[`docs/DESPLIEGUE_EC2.md`](../DESPLIEGUE_EC2.md).

## Abrir el proyecto en Visual Studio Code

**En el PC.**

- Desde una terminal en la raíz del proyecto: `code .`. También puedes usar *Archivo → Abrir carpeta…* y
  elegir `C:\Users\<usuario>\ML\NBA-Predict-Analytics`.
- Para que VS Code use el entorno del proyecto: `Ctrl+Shift+P` → *Python: Select Interpreter* → `.venv`.
- La terminal integrada (`` Ctrl+` ``) activa el `.venv` automáticamente.
- Los archivos Markdown se previsualizan con `Ctrl+Shift+V`. Los diagramas Mermaid necesitan la extensión
  *Markdown Preview Mermaid Support*.
- Los Parquet de `data/` no se abren como texto. Para explorarlos usa Python, por ejemplo:

  ```
  python -c "import pandas as pd; print(pd.read_parquet('data/processed/games.parquet').tail())"
  ```

  También sirve una extensión de visor de Parquet.

**En la EC2 (archivos del servidor).**

1. Instala la extensión **Remote - SSH**.
2. `Ctrl+Shift+P` → *Remote-SSH: Open SSH Configuration File* y agrega este bloque. La IP cambia cada vez que se
   enciende la instancia, así que hay que actualizarla:

   ```
   Host nba-ec2
       HostName <IP-pública>
       User ubuntu
       IdentityFile C:\Users\<usuario>\Downloads\Webserverm4.pem
   ```

3. `Ctrl+Shift+P` → *Remote-SSH: Connect to Host* → `nba-ec2` → *Abrir carpeta* → `/home/ubuntu/nba-predict`.

No edites el código directamente en la EC2. Edítalo en el PC y súbelo con `deploy/update_code.sh`, para que el
PC, Git y el servidor no se desincronicen.

## Errores comunes

Consulta [`docs/ERRORES_COMUNES.md`](../ERRORES_COMUNES.md) o ejecuta `python -m scripts.doctor`.
