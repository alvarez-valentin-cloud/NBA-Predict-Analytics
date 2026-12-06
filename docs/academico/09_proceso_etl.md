# 9. Proceso ETL

```
NBA.com (nba_api)
   │  Extract     etl/extract.py, etl/schedule.py          -> data/raw/   (Parquet, copia en S3 raw/)
   v
Transform        etl/transform.py (limpieza y validación)  -> data/processed/
   │             etl/features.py  (variables sin fuga)      -> data/features/
   v
Load             etl/load.py (Parquet + reporte de calidad) -> S3 processed/ y features/
                 backend/database/loader.py                 -> PostgreSQL (UPSERT idempotente)
```

Ejecución (igual en Windows y Ubuntu, desde la raíz con el `.venv` activo):

```
python -m etl.extract --start-year 2026      # temporada en curso (las pasadas ya están en disco)
python -m etl.schedule                       # calendario de la temporada actual
python -m etl.load                           # raw -> processed -> features
python -m backend.database.loader            # PostgreSQL (incremental; --full para todo)
```

`python -m scripts.daily` ejecuta toda la secuencia, más las predicciones.

## 9.1 Extracción

- **Fuente:** `nba_api` 1.12.0, una librería gratuita que consulta `stats.nba.com`.
  - `leaguegamelog` a nivel de equipo (T) y de jugador (P), para temporada regular y *playoffs*.
  - `scheduleleaguev2` para el calendario: partidos futuros, estado y local designado.
- **Robustez.**
  - Reintentos con espera creciente y pausa entre peticiones.
  - Las temporadas pasadas no se vuelven a descargar; solo la actual (o todo con `--force`).
  - Se guarda la columna `EXTRACTED_AT` (UTC) para trazabilidad.
- **Plan C del calendario:** `python -m etl.schedule --file calendario.csv`, por si el endpoint cambia.
- **Restricción:** `stats.nba.com` bloquea las IPs de nube, así que la extracción corre en el PC.

## 9.2 Transformación: limpieza y validación (`etl/transform.py`)

**Equipos.** Resultado: 28,914 filas, ninguna descartada en la última corrida.

| Regla | Resultado |
|---|---|
| Duplicados (GAME_ID, TEAM_ID) | Se eliminan (0) |
| Faltan estadísticas básicas (PTS, FGM, FGA, REB, AST, TOV) | Se eliminan (0) |
| Partidos en curso al extraer (`WL` vacío, estadísticas parciales) | Se eliminan (0 en la última corrida) |
| Cada partido debe tener exactamente dos equipos | Se eliminan los incompletos (0) |
| Localía: `vs.` = local, `@` = visitante; exactamente un local por partido | En sede neutral (ambos con "@") se usa el **local designado del calendario**: 22 filas (11 partidos) recuperadas |
| Porcentajes de tiro | Se recalculan (FGM/FGA) para evitar nulos |
| Descanso | `DAYS_SINCE_LAST` (tope 7) y `B2B` (días consecutivos) |
| Rival | Se agregan las columnas `OPP_*` y la indicadora `WIN` |

**Jugadores.** Resultado: 308,147 filas crudas y 306,894 limpias.

| Regla | Resultado |
|---|---|
| Duplicados (GAME_ID, PLAYER_ID) | Se eliminan (0) |
| Minutos 0 o faltantes | Se eliminan (1,253) |
| Validez física: valores negativos, más de 70 minutos, anotados mayores que intentados | Se eliminan (0) |
| Consistencia PTS = 2·FGM + FG3M + FTM | Solo se reporta (0 inconsistentes) |
| Rival y localía tomados de la tabla de equipos (más confiable que el texto) | Sin contexto de equipo se eliminan (0) |
| Atípicos: z-score robusto (mediana y MAD) mayor que 4 por jugador y temporada | **Se marcan, no se eliminan** (7,650). Un partido de 60 puntos es real |

Cada corrida escribe el reporte en `data/processed/quality_report.json`.

## 9.3 Transformación: ingeniería de variables (`etl/features.py`)

**Regla de oro:** toda variable de un partido se calcula **solo con partidos anteriores**, aplicando
`shift(1)` antes de cualquier promedio móvil o acumulado. Hay pruebas automáticas en
`tests/test_no_leakage.py` que lo verifican: si se altera el resultado de un partido, sus propias variables no
cambian.

- **Partidos (83 variables).**
  - Promedios de los últimos 5 y 10 partidos de cada equipo: puntos a favor y en contra, % de tiro, rebotes,
    asistencias, pérdidas, +/- y % de victorias.
  - Promedio de la temporada mezclado con la temporada previa, para estabilizar el inicio de temporada:
    (suma + 10·promedio previo) / (n + 10).
  - Descanso, back-to-back, historial directo y diferencias local − visitante.
- **Jugadores (55 variables).**
  - Promedios de los últimos 5 y 10 partidos de PTS, REB, AST, PRA, minutos, tiros y porcentajes.
  - Promedio de temporada (mezclado), promedio contra el rival y en el mismo tipo de sede.
  - Partidos previos y descanso.
  - Contexto del equipo propio y del rival: ritmo ofensivo, defensa, rebotes y descanso.
- **Partición temporal** (`SPLIT`): train, val, test y live por temporada.
- **Inferencia.** `models/inference.py` reutiliza **las mismas funciones**, agregando filas futuras con
  estadísticas en cero que nunca entran en sus propias variables. Se verificó contra el ETL con datos reales:
  la diferencia máxima fue de 1e-16.

## 9.4 Carga

- **Archivos.** Parquet en `data/processed/` y `data/features/`, con el catálogo `feature_catalog.json` y el
  reporte de calidad. Se copian a S3 con `--upload`.
- **PostgreSQL** (`backend/database/loader.py`).
  - UPSERT idempotente: se puede repetir sin duplicar.
  - Carga diaria incremental (estadísticas de los últimos 7 días, ~4 s) y carga completa con `--full`
    (~30 s para 306,894 filas de jugadores).
  - También registra los modelos activos, sus métricas, las corridas de predicción y la evaluación live.
- **Verificación.** Los totales en la base se compararon con los Parquet (por ejemplo, PTS y PRA totales
  idénticos).
