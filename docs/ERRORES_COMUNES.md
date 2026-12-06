# Errores comunes y cómo resolverlos

Primero ejecuta el diagnóstico, que revisa versiones, archivos, base de datos y API, y sugiere la solución:

```
python -m scripts.doctor
```

Todos los comandos se ejecutan desde la raíz del proyecto con el `.venv` activo. Son iguales en Windows
(PowerShell) y en Ubuntu, salvo donde se indica.

| Activar el entorno | Comando |
|---|---|
| Windows (PowerShell) | `.\.venv\Scripts\Activate.ps1` |
| Ubuntu | `source .venv/bin/activate` |

## Rutina diaria (`python -m scripts.daily`)

| Síntoma | Causa | Solución |
|---|---|---|
| `extract` tarda o falla con `ReadTimeout` / `ConnectionError` | NBA.com lenta o limitando peticiones | Reintenta en unos minutos. Para seguir con lo ya descargado: `python -m scripts.daily --skip extract` |
| `extract` falla siempre desde EC2 | `stats.nba.com` bloquea las IPs de nube | Es esperado: extracción, ETL y predicción se hacen en el PC y se suben a S3 |
| Aviso `N partidos ya jugados no están en data/processed` | La extracción no trajo los últimos resultados o hubo un partido sin local claro | Repite la rutina. Si persiste, revisa `data/processed/quality_report.json` (`rows_bad_home_away`) |
| `rows_bad_home_away` > 0 | Partido en sede neutral (NBA.com escribe "@" para los dos equipos) sin calendario de esa temporada | `python -m etl.schedule --season 2024-25,2025-26,2026-27` y luego `python -m etl.load` |
| `schedule` falla | Cambió o se cayó `scheduleleaguev2` | Plan C: `python -m etl.schedule --file calendario.csv` (columnas mínimas: GAME_ID, GAME_DATE, HOME_TEAM_ID, AWAY_TEAM_ID) |
| `predict`: `No hay partidos de temporada regular por jugar...` | Día sin partidos (All-Star, fin de temporada) o calendario viejo | Usa `--days 7`, o actualiza el calendario |
| `database`: `connection refused` / `OperationalError` | PostgreSQL apagado | Local: `docker compose up -d`. EC2: `sudo systemctl start postgresql` |
| `database` tarda ~2 minutos en conectar (Windows) | `localhost` intenta IPv6 primero | Usa `127.0.0.1` en `DATABASE_URL` / `POSTGRES_HOST` |
| `database`: error de columna o tabla inexistente | Cambió el esquema (no hay Alembic) | `python -m backend.database.loader --reset` (~35 s; borra y recarga todo desde los Parquet) |
| Partidos antiguos corregidos no aparecen en la base | La carga diaria solo cubre los últimos 7 días | `python -m backend.database.loader --full` |
| `upload`: `ExpiredToken` / `InvalidClientTokenId` | Credenciales del Learner Lab vencidas (duran 4 h) | Inicia el lab, copia las nuevas de AWS Details a `~/.aws/credentials` y repite: `python -m scripts.daily --upload --only upload` |
| La rutina se detiene a la mitad | Cualquier paso devolvió error | El mensaje final dice cómo continuar: `python -m scripts.daily --only <pasos restantes>` |

## API (`uvicorn backend.main:app --host 127.0.0.1 --port 8000`)

| Síntoma | Causa | Solución |
|---|---|---|
| `/health` con `"status": "degradado"` | Falta la base o los modelos; el motivo está en `detail` | Según `detail`: levanta PostgreSQL o descarga los modelos (`python -m storage.s3_client down models models/saved`) |
| `POST /predict/...` responde **503** | No se pudieron cargar modelos o datos | Igual que arriba. La API recarga sola al aparecer los archivos (revisa cada 30 s) |
| **422**: `ya se jugó o está en curso` o `debe ser posterior a los datos` | Solo se predicen partidos posteriores a `data_as_of` | Pide un partido futuro o actualiza los datos |
| **422**: `fuera del dominio del modelo` | El jugador tiene menos de 5 partidos previos o menos de 10 minutos de promedio en los últimos 10 | Esperado: el modelo no es fiable para esos jugadores |
| **422**: `ese equipo no participa en <game_id>` | El jugador no está en ninguno de los dos equipos del partido | Elige el partido de su equipo, o un partido hipotético con rival, sede y fecha |
| **404** | Jugador, equipo o partido inexistente | Comprueba el ID con `/players?name=` o `/games` |
| Predicciones con datos viejos después de la rutina | La recarga revisa los archivos cada 30 s | Espera medio minuto. `models_loaded_at` en `/health` indica la última carga |
| `ImportError` / `ModuleNotFoundError` | No se ejecutó desde la raíz o no está activo el `.venv` | Ejecuta desde la raíz con el entorno activo |
| Advertencias o resultados raros al cargar `joblib` | La versión de scikit-learn difiere de la del entrenamiento | `python -m scripts.doctor` lo detecta; instala la versión de `requirements.txt` |
| `Address already in use` (puerto 8000) | Ya hay otra API corriendo | Windows: `Get-NetTCPConnection -LocalPort 8000`. Ubuntu: `sudo ss -ltnp \| grep 8000` |

## Dashboard (`streamlit run frontend/dashboard.py`)

| Síntoma | Causa | Solución |
|---|---|---|
| `No se pudo conectar con la API` | API apagada o `API_URL` incorrecta | Enciende la API. Por defecto se usa `http://127.0.0.1:8000` |
| Datos sin actualizar tras la rutina | Caché de 5 minutos | Espera, o usa el menú ⋮ → *Clear cache* |
| Los cambios de código no se ven | Streamlit no recarga los módulos importados (`frontend/views`) | Reinicia `streamlit run` |
| Sin partidos en el dashboard | No hay predicciones para hoy o los próximos días | Ejecuta la rutina diaria (`predict` y `database`) |

## Pruebas (`python -m pytest -q`)

| Síntoma | Causa | Solución |
|---|---|---|
| Fallan pruebas de base de datos o API | No deberían necesitar PostgreSQL ni modelos reales: usan SQLite y modelos sintéticos | Revisa el mensaje. Ninguna prueba requiere red ni AWS |
| Las pruebas tardan ~1 minuto | Entrenan modelos pequeños y ejecutan Streamlit `AppTest` | Es normal. Para una sola prueba: `python -m pytest -q tests/test_integration.py` |
