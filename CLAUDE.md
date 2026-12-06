# NBA Predict Analytics: contexto del proyecto para Claude Code

Proyecto académico en Python (usuario en México, idioma de trabajo: **español**). El prompt maestro original
está en `docs/PROMPT_MAESTRO.md` (sección 14 = fases, 15 = reglas): léelo al empezar, define alcance, fases y reglas. Este archivo resume el
**estado actual** y las decisiones ya tomadas. Si algo aquí contradice el código real, manda el código.

## Entorno del usuario

- Windows 11, PowerShell, entorno virtual `.venv` en la raíz (`C:\Users\alvar\ML\NBA-Predict-Analytics`).
- Ejecutar siempre desde la raíz con `python -m paquete.modulo` y con el `.venv` activo.
- Cuando des comandos, da la versión de **Windows (PowerShell)** y la de **Ubuntu** si difieren.
- AWS Academy Learner Lab: presupuesto de 40 USD, sesiones de 4 h, credenciales temporales que se renuevan en cada
  sesión (viven en `~/.aws/credentials`, fuera del repo). Rol disponible: `LabRole` / `LabInstanceProfile`
  (no se pueden crear roles IAM). **No enciendas la instancia EC2 ni crees o modifiques recursos de AWS** sin pedir confirmación y
  estimar el costo antes (la enciende el usuario).
- **No leas, imprimas ni subas** `.env`, `*.pem`, `~/.aws/`, tokens de GitHub ni credenciales. Nunca los pegues
  en commits, logs o respuestas.

## Reglas del proyecto (del prompt maestro)

- No inventar estadísticas ni resultados. No presentar predicciones como certezas. Mostrar siempre fecha de
  generación, temporada analizada y advertencia de incertidumbre.
- Sin data leakage: toda variable usa solo partidos anteriores (`shift(1)` antes de medias móviles); partición
  temporal; el escalado va dentro de pipelines ajustados solo con train.
- Sin APIs de pago. Sin servicios caros de AWS (RDS, SageMaker, etc.). Una sola EC2 + S3.
- Probabilidades de líneas por distribución predictiva o simulación, nunca porcentajes inventados.
- Trabajar **por fases** y no pasar a la siguiente sin verificar la actual (código, comandos de ejecución,
  pruebas y errores comunes). Priorizar que funcione sobre el diseño visual.
- Uso educativo: el dashboard puede parecer una casa de apuestas en estilo, pero **sin dinero, sin apuestas
  reales y sin enlaces a casas de apuestas**. Sin logos de la NBA (marcas); usar insignias con abreviaturas.

## Hecho hasta ahora

| Fase | Estado |
|---|---|
| 1 Arquitectura | Hecha |
| 2 Datos (`etl/extract.py`, `storage/s3_client.py`) | Hecha. Datos 2015-16 a la fecha en `data/raw` y en S3 |
| 3 ETL y features (`etl/transform.py`, `features.py`, `load.py`) | Hecha (`python -m pytest -q`: 59 pruebas en total) |
| 4 Modelos (`models/...`, `scripts/check_games.py`) | Hecha, con dispersión por nivel y recalibración G |
| 4b Calendario e inferencia (`etl/schedule.py`, `models/inference.py`) | Hecha (ver sección 4b) |
| 5 PostgreSQL (`backend/database/`, `docker-compose.yml`) | Hecha (ver sección 5) |
| 6 FastAPI (`backend/main.py`, `routes/`, `schemas/`, `services/`) | Hecha (ver sección 6) |
| 7 Streamlit (`frontend/`, `.streamlit/config.toml`) | Hecha (ver sección 7) |
| 8 Integración y pruebas (`scripts/daily.py`, `scripts/doctor.py`) | Hecha (ver sección 8) |
| 9 Despliegue EC2 (`deploy/`, `scripts/sync_from_s3.py`, `docs/DESPLIEGUE_EC2.md`) | Hecha (ver sección 9) |
| 10 Documentación (`docs/academico/`, `README.md`, `architecture.md`) | Hecha (ver sección 10) |

### Datos y particiones (fecha de referencia: diciembre 2026)

- Partición temporal por temporadas: train 2015-16 a 2022-23, val 2023-24, test 2024-25 y 2025-26,
  **live** 2026-27 (en curso). Las métricas oficiales (selección en val, evaluación en test) nunca la usan.
  **Decisión (dic 2026):** el *modelo de producción* sí se reajusta con todos los partidos ya jugados, incluida la
  temporada live (`allx` en `train_games.py` y `train_players.py`), porque son los datos más recientes. No es
  leakage: solo afecta a predicciones de partidos futuros.
- Los partidos **en curso** al extraer llegan con `WL` vacío y estadísticas parciales: `etl/transform.py` los
  descarta (`rows_unfinished_games` en `quality_report.json`).
- Entrenamiento solo con temporada regular. Jugadores: `PRIOR_GAMES >= 5` y `MIN_L10 >= 10`.
- 83 variables para partidos y 55 para jugadores (catálogo en `data/features/feature_catalog.json`).
- `data/` y `models/saved/` no van a Git (datos sujetos a los términos de NBA.com). Viajan por S3
  (`python -m storage.s3_client up|down|ls|ensure`). El bucket está en la variable `S3_BUCKET` de `.env`.

### Restricción clave: la NBA API no responde desde AWS

`stats.nba.com` descarta conexiones de IPs de nube (AWS, GCP, Azure). Por eso **extracción, ETL y entrenamiento
corren en el PC del usuario**, y EC2 solo sirve (API, dashboard, PostgreSQL) usando lo que descarga de S3.
Las predicciones se generan en el PC y se suben a `predictions/` (patrón snapshot).

Rutina diaria en el PC (Windows y Ubuntu, iguales): **`python -m scripts.daily`** (agrega `--upload` para S3)
hace todo esto en orden y se detiene en el primer error:
```
python -m etl.extract --start-year 2026   # temporada en curso (las pasadas ya están en disco)
python -m etl.load                        # processed + features
python -m etl.schedule                    # calendario -> data/raw/schedule/schedule_2026-27.parquet
python -m models.inference --days 3       # -> data/predictions/<fecha>/ y data/predictions/latest/
python -m models.inference --upload       # además sube a S3 predictions/ (requiere credenciales vigentes)
python -m backend.database.loader         # PostgreSQL: incremental (estadísticas de los últimos 7 días)
```
Calendario: la CDN (`scheduleLeagueV2.json` y `_1.json`) da **403** incluso con cabeceras de navegador;
`nba_api.stats.endpoints.scheduleleaguev2` **funciona** (nba_api 1.12.0) y es la fuente de `etl/schedule.py`.
Plan C ya implementado: `python -m etl.schedule --file calendario.csv` (columnas mínimas GAME_ID, GAME_DATE,
HOME_TEAM_ID, AWAY_TEAM_ID).

### Resultados en test (temporadas nunca vistas)

**Partidos** (`models/saved/game_model.joblib`: `win_model`, `win_source`, `calibrator`, `margin_model`,
`total_model`, `margin_sigma`, `features`, `meta`; ganadores: Logistic Regression para victoria y Ridge para
margen y total):
- Victoria local: accuracy 0.679 (baseline "siempre local" 0.549), ROC-AUC 0.730, Brier 0.2086 (baseline 0.2481).
  (Reentrenado el 6-dic-2026 con los 11 partidos en sede neutral; antes 0.681 y 0.2085: el test ganó 9 partidos.)
- Margen: MAE 11.20 (baseline 12.85), R² 0.213. Total: MAE 15.11, R² 0.097 (débil, documentar).
- Estable por temporada: accuracy 0.675 (2024-25) y 0.687 (2025-26).
- Probabilidad local = calibrada con Platt; visitante = 1 − local. Marcadores: local = (total + margen) / 2,
  visitante = (total − margen) / 2.
- **Niveles de confianza** (decisión tomada): usar niveles amplios en lugar de bandas finas. Favorito con
  probabilidad menor a 70% → acierto histórico ~60%. Favorito con 70% o más → ~79%. Mostrar junto al nivel su
  acierto histórico. No reajustar la calibración para "arreglar" bandas intermedias (sería sobreajustar al ruido).

**Jugadores** (`models/saved/player_models.joblib`, claves: `models`, `dist`, `selected`, `features`, `filters`,
`meta`; ganador HistGradientBoosting en PTS, REB y AST; PRA = suma):
- R² PTS 0.493, REB 0.437, AST 0.490, PRA 0.550. RMSE modelo vs promedio de últimos 10: PTS 6.19 vs 6.38,
  REB 2.55 vs 2.64, AST 1.88 vs 1.95, PRA 7.96 vs 8.24 (mejora modesta, es normal; documentarlo).
- Probabilidades (`models/probability.py`, `PropDistribution`): Binomial Negativa con **alpha por nivel** (MLE
  en 8 tramos de la media proyectada, interpolación log-log) + **recalibración G del PIT** (F_cal = G(F_NB)),
  ambas ajustadas solo con VAL; Monte Carlo con cópula gaussiana para PRA. Modelos guardados antes del cambio
  siguen funcionando (sin curvas ni G = comportamiento original).
- **Cobertura del 80%: cómo medirla (decisión tomada).** Con conteos enteros el intervalo [q10, q90] con extremos
  contiene más del 80% (sobre todo con medias bajas), así que `coverage_80` se compara con `coverage_80_nominal`
  y la meta de 0.80 se mide con `coverage_80_pit` (PIT aleatorizado), también por quintil de la media.
- Resultado en test (nuevo vs antes): PIT 80% PTS 0.795 (antes 0.703), REB 0.797 (0.783), AST 0.805 (0.791),
  PRA 0.796 (0.745); quintiles de PTS 0.78-0.82 (antes 0.56-0.86). Brier igual o mejor en todo (PTS 0.2339 vs
  0.2351, PRA 0.2256 vs 0.2269). ECE: PTS 0.0174 (=), REB 0.0027 (mejor), AST 0.0024 (mejor), PRA ver abajo.
- Por qué hizo falta G: la NB ata varianza y asimetría; con alpha por nivel la cobertura era buena pero
  P(superar) quedaba ~0.04 baja en todas las líneas (ECE PTS 0.036). G corrige la forma sin tocar la media.
- Límite conocido: PRA aún muestra tendencia por nivel (quintiles 0.72 a 0.84). Su ECE con la muestra por
  defecto de 2000 filas es ruidoso (0.0155 vs 0.0084 antes); con 20 000 filas y 2000 simulaciones: ECE 0.0188 vs
  0.0175 (casi igual, +0.0013), Brier 0.2271 vs 0.2284 (mejor), PIT 0.789 vs 0.731 (mejor).

## Fase 4b (calendario e inferencia): hecha, diciembre 2026

- `etl/schedule.py`: calendario con `scheduleleaguev2`; esquema propio (`GAME_ID`, `GAME_DATE`, `STATUS`
  scheduled/live/final, equipos, `SEASON_TYPE` por prefijo del GAME_ID: 002 = temporada regular).
- `models/inference.py`: reutiliza **las mismas funciones** de `etl/features.py` añadiendo filas futuras con
  estadísticas en cero (nunca entran en sus propias variables). Verificado con datos reales: cortando el
  historial al 27-nov-2026, las variables coinciden con las del ETL (diferencia máxima 1e-16). Varios partidos de
  un equipo en el horizonte = cada uno como "su próximo partido" con la información de hoy; descanso y
  back-to-back salen del calendario.
- Plantilla probable: último partido del jugador con ese equipo dentro de los últimos 5 del equipo + filtros de
  rotación. Contra lo real (27-nov): 207 de 214 jugadores de rotación detectados, pero 47 incluidos no jugaron
  (lesiones o descansos): no hay fuente gratuita de bajas; se avisa en `meta.json` y en consola.
- Salida: `data/predictions/<fecha local>/` y `latest/`: `games.parquet` (P local/visitante, favorito, nivel de
  confianza con acierto histórico calculado de `test_predictions_games.parquet`, margen, total, marcadores,
  descanso), `players.parquet` (PTS/REB/AST/PRA: proyección, q10/q50/q90, línea por defecto X.5 con P(superar) y
  P(por debajo), más L5, L10, temporada, vs rival, misma sede y minutos) y `meta.json` (fecha de generación,
  temporada, datos hasta, advertencia). La API recalculará líneas personalizadas con `dist.probs`.
- Pruebas: 28 en total (`tests/test_dispersion.py`, `test_inference.py`, `test_transform.py` nuevas).

## Fase 5 (PostgreSQL + SQLAlchemy 2.x): hecha, diciembre 2026

- Local: `docker compose up -d` (Postgres 16, contenedor `nba-postgres`, solo en 127.0.0.1, volumen `nba_pgdata`).
  En EC2 se instalará con apt (Fase 9). URL: `DATABASE_URL` o `POSTGRES_*` en `.env` (ver `.env.example`).
  **Usar `127.0.0.1`, no `localhost`**: en Windows `localhost` intenta IPv6 primero y tarda ~130 s en conectar.
- `backend/database/models.py`: `teams`, `players` (con `search_name` sin acentos), `games` (jugados +
  calendario; `status` scheduled/live/final; sin pretemporada), `team_game_stats`, `player_game_stats` (`pra`
  columna generada), `model_registry`, `evaluations` (split validation/test/live), `prediction_runs`,
  `game_predictions`, `player_predictions` (formato largo por estadística). Sin redundancia: nombres, rival,
  P(visitante), favorito y marcadores proyectados se derivan en `queries.py`.
- `backend/database/loader.py`: UPSERT idempotente (PostgreSQL y SQLite). Primera vez `--create`; diario sin
  flags (estadísticas de los últimos 7 días, ~4 s); `--full`; `--only pasos`; `--reset` borra y recrea (no hay
  Alembic: tras cambiar el esquema, `--reset`; tarda ~35 s). Carga completa: 306 602 filas de jugadores en ~28 s;
  totales verificados contra Parquet.
- Evaluación **live**: para cada partido se usa la última corrida con `data_as_of < game_date` (sin fuga);
  partidos: accuracy, Brier, log loss; jugadores: MAE, cobertura [q10, q90], Brier de la línea y tasa de
  "predicho pero no jugó". `prediction_history` aplica el mismo filtro.
- `backend/database/queries.py`: funciones para la API (equipos, búsqueda de jugadores, logs de jugador y equipo,
  próximos partidos con su predicción más reciente, predicciones de jugadores, historial, modelos y métricas).
- `backend/database/session.py`: `session_scope()` y `get_session()` (dependencia para FastAPI).
- Pruebas: `tests/test_database.py` (9, SQLite en archivo temporal, sin Postgres).
- `requirements.txt` estaba roto (solo `scipy`): ahora con versiones fijadas.

## Fase 6 (FastAPI + Pydantic): hecha, diciembre 2026

- Ejecutar: `uvicorn backend.main:app --host 127.0.0.1 --port 8000` (Swagger en `/docs`, ReDoc en `/redoc`).
- GET (PostgreSQL): `/health`, `/teams`, `/teams/{id}/stats`, `/players?name=`, `/players/{id}/stats` (log +
  promedios last5/last10/season), `/games?start=&days=` (con la predicción guardada más reciente),
  `/predictions/players`, `/predictions/history` (con resumen accuracy/Brier), `/model/info`, `/model/metrics`.
- POST (modelos joblib + `data/processed`, sin base): `/predict/game` (game_id del calendario o local,
  visitante y fecha), `/predict/player` (game_id o rival, localía y fecha; líneas personalizadas),
  `/predict/pra`, `/predict/probability` (con jugador o con `mean`; `include_distribution` para el histograma).
- `backend/services/predictor.py` usa las mismas funciones de `models/inference.py`; verificado: la API da
  exactamente lo mismo que el lote (HOU-PHX 0.79130; Booker 24.30 PTS). Solo partidos posteriores a
  `data_as_of`; jugadores fuera del dominio (menos de 5 partidos previos o menos de 10 min en L10) -> 422.
- Errores: 404 (no existe), 422 (validación o imposible de predecir, con mensaje en español), 503 (sin modelos
  o sin base; la API arranca igual y lo informa en `/health`).
- **Decisión:** la variable `*_SEASON` del modelo está mezclada con la temporada anterior
  (`season_avg_shrunk`); para MOSTRAR se usa el promedio simple (`inference.display_season_averages`), en la API
  y en `players.parquet`. Las variables del modelo no cambian.
- Memoria: la API carga `player_games.parquet` (~130 MB en RAM); tenerlo en cuenta en la t3.small (Fase 9).
- Pruebas: `tests/test_api.py` (8, SQLite + modelos pequeños entrenados con datos sintéticos).

## Fase 7 (Streamlit + Plotly): hecha, diciembre 2026

- Ejecutar (con la API encendida): `streamlit run frontend/dashboard.py` -> http://127.0.0.1:8501. URL de la API
  en `API_URL` (por defecto http://127.0.0.1:8000). El dashboard solo habla con la API (`frontend/api.py`).
- Páginas (`frontend/views/`): Dashboard (tarjetas por partido con insignias de abreviatura, barra de
  probabilidad, marcador, confianza y tabla resumen), Partidos (probabilidad, marcador, comparación de los
  últimos 10 en gráficas pequeñas por métrica y tendencia de puntos), Jugadores (buscador sin acentos, partido
  del calendario o hipotético, proyección con rango 10%-90% frente a últ. 5/10/temporada, últimos 15 partidos),
  Calculadora (línea editable, P(superar)/P(por debajo)/P(igual) e histograma por zonas) y Evaluación (métricas
  de test, predicho frente a real, calibración, evolución mensual cortada en el receso y seguimiento live).
- Endpoints nuevos para evaluación: `/model/test-predictions`, `/model/performance`, `/model/calibration`
  (`backend/services/evaluation.py`, leen `models/saved/test_predictions_*.parquet`).
- Estilo: tema oscuro con superficie `#191919`; paleta oscura de referencia (azul `#338ced` = local/superar/
  modelo, naranja `#e76624` = visitante/por debajo, gris = referencia). Node no está instalado, así que no se
  corrió el validador de paleta: se usaron los valores ya validados contra esa misma superficie. Toda gráfica
  tiene tabla alternativa ("Ver tabla") y texto `alt`. Pie de página con fecha de generación, temporada y
  advertencia en todas las vistas con predicciones.
- Verificación visual: capturas con Playwright usando el Chrome instalado (`pip install playwright`, solo
  herramienta local, no está en requirements). Pruebas: `tests/test_frontend.py` (5, AppTest contra la API de
  prueba).

## Fase 8 (integración y pruebas): hecha, diciembre 2026

- `scripts/daily.py`: rutina diaria en un comando (extract, etl, schedule, predict, database y, con `--upload`,
  subida a S3 de processed/, raw/schedule/ y predictions/). `--skip` y `--only` para omitir o reanudar; al fallar
  dice qué comando falló y cómo continuar. Real, 6-dic-2026: ~50 s en total.
- `scripts/doctor.py`: diagnóstico sin modificar nada (Python y paquetes contra `requirements.txt`, scikit-learn
  contra la del entrenamiento, archivos y antigüedad de datos, calendario, predicciones, `.env` y credenciales
  solo si existen, PostgreSQL y API). Código de salida 1 si hay fallas.
- **API con recarga en caliente** (`PredictorHolder` en `backend/services/predictor.py`): revisa cada 30 s las
  fechas de modificación de modelos, `data/processed` y calendarios; si cambian, recarga; si la recarga falla,
  sigue con la versión anterior y lo informa en `/health` (`detail`). `/health` muestra `models_loaded_at`.
  Bug encontrado: `load_predictor is Predictor.from_disk` siempre es False (classmethod); se usa `==`.
- **Sedes neutrales resueltas:** `etl.schedule --season 2024-25,2025-26,2026-27` acepta varias temporadas y
  `etl/transform.load_home_map()` toma el local designado de todos los calendarios solo cuando MATCHUP no lo
  distingue. Se recuperaron 22 filas (11 partidos: México, París, Las Vegas...); `rows_bad_home_away` = 0 y
  `rows_home_from_schedule` = 22 en `quality_report.json`. Base recargada con `--full`.
- Bug corregido: `/predictions/history` daba 500 (faltaban columnas en `prediction_history`); lo detectó la
  primera evaluación live real.
- `models/inference.py`: `main()` se separó en `generate()` y `save_outputs()` (mismo resultado) para probar el
  ciclo con el código real.
- `tests/test_integration.py` (4): ciclo completo de dos días con archivos en carpeta temporal (predicción del
  lote = `/predict/game`, carga incremental, evaluación live e historial con aciertos correctos), recarga en
  caliente, regresión del `is`, y orden, fallo y reanudación de la rutina diaria. Prueba nueva de sede neutral en
  `tests/test_transform.py`.
- Latencias locales: GET 5-20 ms (búsqueda de jugadores ~170 ms), POST de predicción 0.2-0.25 s.
- `docs/ERRORES_COMUNES.md`: síntomas, causas y soluciones de rutina, API, dashboard y pruebas.

## Fase 9 (despliegue EC2): hecha, 6-dic-2026

- `deploy/setup_ec2.sh` (instalador idempotente para Ubuntu 24.04): paquetes, swap de 2 GB, `.venv`, PostgreSQL con
  contraseña aleatoria en `.env` (600, nunca se imprime), sync desde S3, carga completa, systemd y Nginx.
  `deploy/update_code.sh` actualiza el código desde un `git archive` copiado por `scp` (sin GitHub en la EC2).
- systemd: `nba-api` (uvicorn en 127.0.0.1:8000, `--root-path /api`), `nba-dashboard` (Streamlit en
  127.0.0.1:8501), `nba-sync.timer` (al arrancar + cada hora -> `scripts/sync_from_s3.py`: baja solo lo que cambió,
  MD5 vs ETag, escritura atómica, y corre el cargador). Nginx: `/` -> Streamlit con WebSocket, `/api/` -> FastAPI,
  límite de 5 req/s en `/api/predict/`.
- `scripts.daily --upload` ahora sube también `models/` y `raw/static/` (lo que necesita la EC2, ~13 MB).
- Probado en un contenedor `ubuntu:24.04` limpio: instalación completa, carga en ~14 s, API y dashboard detrás de
  Nginx (capturas con Playwright). Memoria medida: API ~0.7 GB, Streamlit ~0.2 GB, PostgreSQL ~0.1 GB:
  t3.small (2 GB) sí, t3.micro no. Botón "Deploy" de Streamlit oculto (`toolbarMode = "viewer"`).
- Costo estimado (us-east-1) con t3.small: ~4.70 USD/mes con 4 h/día. Detalle en `docs/DESPLIEGUE_EC2.md`.
- **Instancia real** (`i-0f11dc2218d327029`, nombre `Webserverm4`, llave `Webserverm4.pem` en Descargas del usuario):
  **m4.large** (8 GB, ~0.10 USD/h), **Ubuntu 26.04** (solo Python 3.14: el instalador pone Python 3.12 con `uv`),
  disco gp3 de 50 GB, rol `LabInstanceProfile`. Es **compartida** con otros proyectos del usuario (`etldb` en su
  PostgreSQL 18, `mi_app`, `proyecto`...): la app vive en `~/nba-predict`; `~/NBA-Predict-Analytics` y
  `~/NBA-Predict-Analytic` son esqueletos viejos del 1-dic que no se tocaron. Con 4 h/día cuesta ~16.6 USD/mes
  (12 de instancia + 0.6 de IPv4 + 4 del disco).
- Security Group `sg-0c1bf77fdf364bfeb` (launch-wizard-3): 80/tcp abierto a todo internet (0.0.0.0/0 y ::/0) por
  decisión del usuario: la instancia solo se enciende para presentar (lunes 7-dic-2026) y se apaga después. 22 y
  5000 ya estaban abiertos a 0.0.0.0/0 y el usuario los deja así. Se queda como m4.large.
- Verificado desde el PC: dashboard en `http://<IP>/` (3 vistas con Playwright), `/api/docs`, `/api/health` ok,
  predicción ~0.5 s, puertos 8000/8501/5432 cerrados desde fuera; sync sin cambios no toca la base. Memoria: API
  ~0.68 GB, Streamlit ~0.08 GB.

## Fase 10 (documentación): hecha, 6-dic-2026

- `docs/academico/`: los 17 entregables del prompt maestro (índice en su `README.md`). 07 (diccionario de datos),
  11 (evaluación) y 15 (API) los genera `python -m scripts.build_docs` desde los Parquet, los `metrics_*.json` y el
  OpenAPI: **volver a ejecutarlo tras reentrenar o cambiar la API**; los demás se escriben a mano con cifras reales.
- Capturas de la app desplegada en `docs/img/` (01-05 vistas, 06 Swagger, 07 /api/health).
- `README.md` y `architecture.md` (estaban vacíos): resumen, resultados, inicio rápido, dónde está cada cosa,
  diagrama Mermaid y modelo de datos. Sin carpeta `config/` (la configuración vive en `.env` y `.streamlit/`).
- `tests/test_docs.py`: toda variable del catálogo tiene descripción.

## Pendientes

1. Los modelos se reentrenaron el 6-dic-2026 con los partidos en sede neutral. Jugadores: regresión idéntica a
   4 decimales; PRA en test ECE 0.0234 y Brier 0.2270 (antes 0.0155 y 0.2256, muestra ruidosa de 2000 filas).
   **S3 `models/` todavía tiene los modelos anteriores**: subirlos antes de la Fase 9 (con autorización).
2. Opcional: G específica para PRA si la tendencia por nivel (0.74 a 0.84) importa en el dashboard.
3. La distribución recalibrada (G) muestra pequeños escalones en algunas probabilidades puntuales (se ve en el
   histograma de la calculadora); no afecta P(superar) ni la calibración medida, pero se podría suavizar.

## Plan de las fases siguientes

- **7 Streamlit:** tema oscuro (`.streamlit/config.toml`), CSS propio, Plotly. Secciones: dashboard, análisis de
  partidos, análisis de jugadores, calculadora de probabilidades (línea editable, histograma con la línea y zonas
  superar y no superar) y evaluación del modelo. No multiplicar probabilidades de varias selecciones
  (están correlacionadas).
- **8 Integración y pruebas. 9 Despliegue EC2** (Ubuntu 24.04, t3.small, systemd, Nginx, rol `LabInstanceProfile`,
  puertos 8000, 8501 y 5432 cerrados al exterior, IP pública cambia al reiniciar, **misma versión de
  scikit-learn que en el PC**, ver `meta` del modelo). Control de costos: apagar al terminar, sin Elastic IP.
  **10 Documentación:** los 17 entregables del prompt maestro (CRISP-DM, diccionario de datos, limitaciones, etc.).

## Estilo de trabajo esperado

- Responde en español, claro y directo. Explica qué vas a hacer, qué archivos tocas y cómo probarlo.
- Antes de afirmar que algo funciona, ejecútalo (pytest, el módulo, una consulta real). Si no pudiste probarlo, dilo.
- Cambios pequeños y verificables. No reescribas módulos que ya pasan sus pruebas sin motivo.
- Commits en español, sin archivos de datos, modelos ni secretos. No hagas `git push` sin que el usuario lo pida.
- Si dudas entre dos caminos y la decisión cuesta dinero (AWS) o es difícil de revertir, pregunta primero.
