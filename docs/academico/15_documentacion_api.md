# 15. Documentación de la API

> Generado automáticamente con `python -m scripts.build_docs` el 2026-12-06 01:22 a partir de los archivos del proyecto. No editar a mano.

API REST con FastAPI. Documentación interactiva: `/docs` (Swagger) y `/redoc` en local (`http://127.0.0.1:8000/docs`); en la EC2 bajo el prefijo `/api` (`http://<IP>/api/docs`).

Códigos de error: **404** recurso inexistente, **422** validación o predicción imposible (mensaje en español), **503** sin base de datos o sin modelos (la API arranca igual y lo informa en `/health`).

## Endpoints

(`?` = parámetro opcional)

| Método | Ruta | Descripción | Parámetros | Cuerpo | Grupo |
|---|---|---|---|---|---|
| GET | `/health` | Estado de la API, la base y los modelos |  |  | estado |
| GET | `/teams` | Lista de equipos |  |  | equipos y jugadores |
| GET | `/teams/{team_id}/stats` | Partidos recientes de un equipo | `team_id`, `season`?, `last_n`? |  | equipos y jugadores |
| GET | `/players` | Buscar jugadores | `name`?, `season`?, `limit`? |  | equipos y jugadores |
| GET | `/players/{player_id}/stats` | Estadísticas de un jugador por partido y promedios (últimos 5, últimos 10, temporada) | `player_id`, `season`? |  | equipos y jugadores |
| GET | `/games` | Próximos partidos | `start`?, `days`? |  | partidos |
| GET | `/predictions/players` | Proyecciones de jugadores de la corrida más reciente de cada partido | `game_id`?, `player_id`?, `stat`? |  | predicciones guardadas |
| GET | `/predictions/history` | Predicciones anteriores contra el resultado | `start`?, `end`?, `team_id`?, `limit`? |  | predicciones guardadas |
| POST | `/predict/game` | Predecir un partido |  | `GameRequest` | predicción |
| POST | `/predict/player` | Proyección individual (PTS, REB, AST y PRA) |  | `PlayerRequest` | predicción |
| POST | `/predict/pra` | Proyección de PRA |  | `PRARequest` | predicción |
| POST | `/predict/probability` | Probabilidad de superar una línea |  | `ProbabilityRequest` | predicción |
| GET | `/model/info` | Modelos activos |  |  | modelos |
| GET | `/model/metrics` | Métricas del modelo activo | `name`?, `split`? |  | modelos |
| GET | `/model/test-predictions` | Predicción frente a valor real (test, muestra) | `name`?, `target`?, `limit`? |  | modelos |
| GET | `/model/performance` | Evolución mensual del rendimiento en test | `name`?, `target`? |  | modelos |
| GET | `/model/calibration` | Tabla de calibración en test | `name`?, `stat`? |  | modelos |

## Esquemas de entrada (POST)

### GameRequest

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `game_id` | string \| null | no |  |
| `home_team_id` | integer \| null | no |  |
| `away_team_id` | integer \| null | no |  |
| `game_date` | string \| null | no |  |

### PRARequest

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `player_id` | integer | sí |  |
| `game_id` | string \| null | no |  |
| `opponent_team_id` | integer \| null | no |  |
| `is_home` | boolean \| null | no |  |
| `game_date` | string \| null | no |  |
| `line` | number \| null | no | Por defecto, la proyección redondeada a X.5 |

### PlayerRequest

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `player_id` | integer | sí |  |
| `game_id` | string \| null | no |  |
| `opponent_team_id` | integer \| null | no |  |
| `is_home` | boolean \| null | no |  |
| `game_date` | string \| null | no |  |
| `lines` | object \| null | no | Líneas personalizadas por estadística; por defecto, la proyección redondeada a X.5 |

### ProbabilityRequest

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `stat` | string | sí |  |
| `line` | number | sí | Línea a evaluar; con X.5 no hay empate, con enteros sí (p_push) |
| `player_id` | integer \| null | no |  |
| `game_id` | string \| null | no |  |
| `opponent_team_id` | integer \| null | no |  |
| `is_home` | boolean \| null | no |  |
| `game_date` | string \| null | no |  |
| `mean` | number \| null | no | Media proyectada (sin jugador) |
| `include_distribution` | boolean | no | Incluir P(valor) para dibujar el histograma |

## Ejemplos

Windows (PowerShell) usa `curl.exe`; en Ubuntu, `curl`. Base local `http://127.0.0.1:8000`; en la EC2 `http://<IP>/api`.

```
curl "http://127.0.0.1:8000/health"
curl "http://127.0.0.1:8000/games?days=3"
curl "http://127.0.0.1:8000/players?name=jokic"
curl -X POST "http://127.0.0.1:8000/predict/game" -H "Content-Type: application/json" -d "{\"game_id\": \"0022601212\"}"
curl -X POST "http://127.0.0.1:8000/predict/probability" -H "Content-Type: application/json" -d "{\"player_id\": 203999, \"stat\": \"PTS\", \"line\": 24.5, \"opponent_team_id\": 1610612758, \"is_home\": true, \"game_date\": \"2026-12-08\"}"
```

Las predicciones son estimaciones con incertidumbre, no certezas ni recomendaciones de apuesta. No multiplicar
probabilidades de varias selecciones: están correlacionadas.
