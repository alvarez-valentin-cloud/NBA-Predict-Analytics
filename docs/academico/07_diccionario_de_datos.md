# 7. Diccionario de datos

> Generado automáticamente con `python -m scripts.build_docs` el 2026-12-06 01:22 a partir de los archivos del proyecto. No editar a mano.

Fuente: NBA.com mediante la librería `nba_api` (endpoints `leaguegamelog` y `scheduleleaguev2`), temporadas 2015-16 a 2026-27. Formato de almacenamiento: Parquet (`data/`, copia en S3) y PostgreSQL.

## 7.1 Tablas procesadas (`data/processed/`)

### games.parquet

Un renglón por partido (temporada regular y playoffs): marcador y objetivos de los modelos. Filas: **14,457**.

| Columna | Tipo | Nulos | Ejemplo | Descripción |
|---|---|---|---|---|
| `GAME_ID` | str | 0.0% | 0022000856 | Identificador del partido (prefijo 002 = temporada regular) |
| `GAME_DATE` | datetime64[us] | 0.0% | 2021-04-17 00:00:00 | Fecha del partido |
| `SEASON` | str | 0.0% | 2020-21 | Temporada (p. ej. 2026-27) |
| `SEASON_TYPE` | str | 0.0% | Regular Season | Tipo de temporada (Regular Season, Playoffs) |
| `HOME_TEAM_ID` | int64 | 0.0% | 1610612764 | Equipo local |
| `HOME_ABBR` | str | 0.0% | WAS | Abreviatura del local |
| `HOME_PTS` | int64 | 0.0% | 121 | Puntos del local |
| `AWAY_TEAM_ID` | int64 | 0.0% | 1610612765 | Equipo visitante |
| `AWAY_ABBR` | str | 0.0% | DET | Abreviatura del visitante |
| `AWAY_PTS` | int64 | 0.0% | 100 | Puntos del visitante |
| `HOME_WIN` | int64 | 0.0% | 1 | 1 si ganó el local |
| `MARGIN` | int64 | 0.0% | 21 | Margen: puntos local - visitante |
| `TOTAL` | int64 | 0.0% | 221 | Puntos totales del partido |

### team_games.parquet

Un renglón por equipo y partido: estadísticas de caja, localía, descanso y datos del rival. Filas: **28,914**.

| Columna | Tipo | Nulos | Ejemplo | Descripción |
|---|---|---|---|---|
| `SEASON_ID` | str | 0.0% | 22020 | Identificador de temporada de NBA.com (p. ej. 22026) |
| `TEAM_ID` | int64 | 0.0% | 1610612765 | Identificador del equipo (NBA.com) |
| `TEAM_ABBREVIATION` | str | 0.0% | DET | Abreviatura del equipo (p. ej. DEN) |
| `TEAM_NAME` | str | 0.0% | Detroit Pistons | Nombre del equipo |
| `GAME_ID` | str | 0.0% | 0022000856 | Identificador del partido (prefijo 002 = temporada regular) |
| `GAME_DATE` | datetime64[us] | 0.0% | 2021-04-17 00:00:00 | Fecha del partido |
| `MATCHUP` | str | 0.0% | DET @ WAS | Texto del enfrentamiento ('DEN vs. SAC' local, 'DEN @ SAC' visitante) |
| `WL` | str | 0.0% | L | Resultado (W/L) |
| `MIN` | int64 | 0.0% | 240 | Minutos jugados |
| `FGM` | int64 | 0.0% | 37 | Tiros de campo anotados |
| `FGA` | int64 | 0.0% | 84 | Tiros de campo intentados |
| `FG_PCT` | float64 | 0.0% | 0.44047619047619047 | Porcentaje de tiro de campo (recalculado FGM/FGA) |
| `FG3M` | int64 | 0.0% | 9 | Triples anotados |
| `FG3A` | int64 | 0.0% | 27 | Triples intentados |
| `FG3_PCT` | float64 | 0.0% | 0.3333333333333333 | Porcentaje de triples (recalculado) |
| `FTM` | int64 | 0.0% | 17 | Tiros libres anotados |
| `FTA` | int64 | 0.0% | 23 | Tiros libres intentados |
| `FT_PCT` | float64 | 0.0% | 0.7391304347826086 | Porcentaje de tiros libres (recalculado) |
| `OREB` | int64 | 0.0% | 9 | Rebotes ofensivos |
| `DREB` | int64 | 0.0% | 36 | Rebotes defensivos |
| `REB` | int64 | 0.0% | 45 | Rebotes totales |
| `AST` | int64 | 0.0% | 19 | Asistencias |
| `STL` | int64 | 0.0% | 7 | Robos |
| `BLK` | int64 | 0.0% | 6 | Tapones |
| `TOV` | int64 | 0.0% | 18 | Pérdidas de balón |
| `PF` | int64 | 0.0% | 20 | Faltas personales |
| `PTS` | int64 | 0.0% | 100 | Puntos |
| `PLUS_MINUS` | int64 | 0.0% | -21 | Diferencia de puntos con el jugador/equipo en cancha |
| `VIDEO_AVAILABLE` | int64 | 0.0% | 1 | Indicador de video en NBA.com |
| `SEASON` | str | 0.0% | 2020-21 | Temporada (p. ej. 2026-27) |
| `SEASON_TYPE` | str | 0.0% | Regular Season | Tipo de temporada (Regular Season, Playoffs) |
| `EXTRACTED_AT` | str | 0.0% | 2026-12-01T05:37:42.215832+00: | Fecha y hora de extracción (UTC) |
| `IS_HOME` | int64 | 0.0% | 0 | 1 si juega de local |
| `DAYS_SINCE_LAST` | int64 | 0.0% | 1 | Días desde el partido anterior del equipo (tope 7) |
| `B2B` | int64 | 0.0% | 1 | 1 si juega en días consecutivos (back-to-back) |
| `OPP_TEAM_ID` | int64 | 0.0% | 1610612764 | Identificador del rival |
| `OPP_PTS` | int64 | 0.0% | 121 | Puntos del rival |
| `OPP_FG_PCT` | float64 | 0.0% | 0.5319148936170213 | Porcentaje de tiro del rival |
| `OPP_FG3_PCT` | float64 | 0.0% | 0.5625 | Porcentaje de triples del rival |
| `OPP_REB` | int64 | 0.0% | 48 | Rebotes del rival |
| `OPP_TOV` | int64 | 0.0% | 14 | Pérdidas del rival |
| `WIN` | int64 | 0.0% | 0 | 1 si ganó |

### player_games.parquet

Un renglón por jugador y partido: estadísticas de caja, PRA, localía y rival. Filas: **306,894**.

| Columna | Tipo | Nulos | Ejemplo | Descripción |
|---|---|---|---|---|
| `SEASON_ID` | str | 0.0% | 22020 | Identificador de temporada de NBA.com (p. ej. 22026) |
| `PLAYER_ID` | int64 | 0.0% | 1627827 | Identificador del jugador (NBA.com) |
| `PLAYER_NAME` | str | 0.0% | Dorian Finney-Smith | Nombre del jugador |
| `TEAM_ID` | int64 | 0.0% | 1610612742 | Identificador del equipo (NBA.com) |
| `TEAM_ABBREVIATION` | str | 0.0% | DAL | Abreviatura del equipo (p. ej. DEN) |
| `TEAM_NAME` | str | 0.0% | Dallas Mavericks | Nombre del equipo |
| `GAME_ID` | str | 0.0% | 0022000442 | Identificador del partido (prefijo 002 = temporada regular) |
| `GAME_DATE` | datetime64[us] | 0.0% | 2021-04-21 00:00:00 | Fecha del partido |
| `MATCHUP` | str | 0.0% | DAL vs. DET | Texto del enfrentamiento ('DEN vs. SAC' local, 'DEN @ SAC' visitante) |
| `WL` | str | 0.0% | W | Resultado (W/L) |
| `MIN` | float64 | 0.0% | 35.0 | Minutos jugados |
| `FGM` | int64 | 0.0% | 4 | Tiros de campo anotados |
| `FGA` | int64 | 0.0% | 7 | Tiros de campo intentados |
| `FG_PCT` | float64 | 0.0% | 0.5714285714285714 | Porcentaje de tiro de campo (recalculado FGM/FGA) |
| `FG3M` | int64 | 0.0% | 3 | Triples anotados |
| `FG3A` | int64 | 0.0% | 6 | Triples intentados |
| `FG3_PCT` | float64 | 0.0% | 0.5 | Porcentaje de triples (recalculado) |
| `FTM` | int64 | 0.0% | 0 | Tiros libres anotados |
| `FTA` | int64 | 0.0% | 0 | Tiros libres intentados |
| `FT_PCT` | float64 | 0.0% | 0.0 | Porcentaje de tiros libres (recalculado) |
| `OREB` | int64 | 0.0% | 0 | Rebotes ofensivos |
| `DREB` | int64 | 0.0% | 3 | Rebotes defensivos |
| `REB` | int64 | 0.0% | 3 | Rebotes totales |
| `AST` | int64 | 0.0% | 0 | Asistencias |
| `STL` | int64 | 0.0% | 1 | Robos |
| `BLK` | int64 | 0.0% | 0 | Tapones |
| `TOV` | int64 | 0.0% | 0 | Pérdidas de balón |
| `PF` | int64 | 0.0% | 3 | Faltas personales |
| `PTS` | int64 | 0.0% | 11 | Puntos |
| `PLUS_MINUS` | int64 | 0.0% | 12 | Diferencia de puntos con el jugador/equipo en cancha |
| `FANTASY_PTS` | float64 | 0.0% | 17.6 | Puntos de fantasía (NBA.com) |
| `VIDEO_AVAILABLE` | int64 | 0.0% | 1 | Indicador de video en NBA.com |
| `SEASON` | str | 0.0% | 2020-21 | Temporada (p. ej. 2026-27) |
| `SEASON_TYPE` | str | 0.0% | Regular Season | Tipo de temporada (Regular Season, Playoffs) |
| `EXTRACTED_AT` | str | 0.0% | 2026-12-01T05:37:47.242024+00: | Fecha y hora de extracción (UTC) |
| `PRA` | int64 | 0.0% | 14 | Puntos + rebotes + asistencias |
| `OPP_TEAM_ID` | int64 | 0.0% | 1610612765 | Identificador del rival |
| `IS_HOME` | int64 | 0.0% | 1 | 1 si juega de local |
| `IS_OUTLIER` | int64 | 0.0% | 0 | Marcado como atípico (se conserva, no se elimina) |

## 7.2 Variables de los modelos (`data/features/`)

Regla común: **toda variable usa solo partidos anteriores** (`shift(1)` antes de cada promedio), así que el resultado del propio partido nunca entra en sus variables. Las ventanas L5 y L10 requieren al menos 2 y 5 partidos previos.

### Modelo de partidos: 83 variables

Objetivos: `HOME_WIN` (1 si gana el local (clasificación)), `HOME_PTS` (puntos del local), `AWAY_PTS` (puntos del visitante), `MARGIN` (margen local - visitante (regresión)), `TOTAL` (puntos totales (regresión)).

| Variable | Descripción |
|---|---|
| `H2H_GAMES` | Enfrentamientos directos previos entre ambos equipos |
| `HOME_H2H_WINRATE` | % de victorias del local en enfrentamientos directos previos |
| `HOME_DAYS_SINCE_LAST` | Local: días de descanso |
| `HOME_B2B` | Local: 1 si juega back-to-back |
| `HOME_PTS_L5` | Local: puntos: promedio de los 5 partidos anteriores |
| `HOME_PTS_L10` | Local: puntos: promedio de los 10 partidos anteriores |
| `HOME_OPP_PTS_L5` | Local: puntos permitidos: promedio de los 5 partidos anteriores |
| `HOME_OPP_PTS_L10` | Local: puntos permitidos: promedio de los 10 partidos anteriores |
| `HOME_FG_PCT_L5` | Local: % de tiro: promedio de los 5 partidos anteriores |
| `HOME_FG_PCT_L10` | Local: % de tiro: promedio de los 10 partidos anteriores |
| `HOME_FG3_PCT_L5` | Local: % de triples: promedio de los 5 partidos anteriores |
| `HOME_FG3_PCT_L10` | Local: % de triples: promedio de los 10 partidos anteriores |
| `HOME_OREB_L5` | Local: rebotes ofensivos: promedio de los 5 partidos anteriores |
| `HOME_OREB_L10` | Local: rebotes ofensivos: promedio de los 10 partidos anteriores |
| `HOME_DREB_L5` | Local: rebotes defensivos: promedio de los 5 partidos anteriores |
| `HOME_DREB_L10` | Local: rebotes defensivos: promedio de los 10 partidos anteriores |
| `HOME_REB_L5` | Local: rebotes: promedio de los 5 partidos anteriores |
| `HOME_REB_L10` | Local: rebotes: promedio de los 10 partidos anteriores |
| `HOME_AST_L5` | Local: asistencias: promedio de los 5 partidos anteriores |
| `HOME_AST_L10` | Local: asistencias: promedio de los 10 partidos anteriores |
| `HOME_TOV_L5` | Local: pérdidas: promedio de los 5 partidos anteriores |
| `HOME_TOV_L10` | Local: pérdidas: promedio de los 10 partidos anteriores |
| `HOME_PLUS_MINUS_L5` | Local: +/-: promedio de los 5 partidos anteriores |
| `HOME_PLUS_MINUS_L10` | Local: +/-: promedio de los 10 partidos anteriores |
| `HOME_WIN_L5` | Local: % de victorias: promedio de los 5 partidos anteriores |
| `HOME_WIN_L10` | Local: % de victorias: promedio de los 10 partidos anteriores |
| `HOME_OPP_FG_PCT_L5` | Local: % de tiro permitido: promedio de los 5 partidos anteriores |
| `HOME_OPP_FG_PCT_L10` | Local: % de tiro permitido: promedio de los 10 partidos anteriores |
| `HOME_PTS_SEASON` | Local: puntos: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `HOME_OPP_PTS_SEASON` | Local: puntos permitidos: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `HOME_FG_PCT_SEASON` | Local: % de tiro: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `HOME_FG3_PCT_SEASON` | Local: % de triples: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `HOME_REB_SEASON` | Local: rebotes: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `HOME_AST_SEASON` | Local: asistencias: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `HOME_TOV_SEASON` | Local: pérdidas: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `HOME_PLUS_MINUS_SEASON` | Local: +/-: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `HOME_WIN_SEASON` | Local: % de victorias: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `HOME_GAMES_PLAYED_SEASON` | Local: partidos jugados en la temporada |
| `AWAY_DAYS_SINCE_LAST` | Visitante: días de descanso |
| `AWAY_B2B` | Visitante: 1 si juega back-to-back |
| `AWAY_PTS_L5` | Visitante: puntos: promedio de los 5 partidos anteriores |
| `AWAY_PTS_L10` | Visitante: puntos: promedio de los 10 partidos anteriores |
| `AWAY_OPP_PTS_L5` | Visitante: puntos permitidos: promedio de los 5 partidos anteriores |
| `AWAY_OPP_PTS_L10` | Visitante: puntos permitidos: promedio de los 10 partidos anteriores |
| `AWAY_FG_PCT_L5` | Visitante: % de tiro: promedio de los 5 partidos anteriores |
| `AWAY_FG_PCT_L10` | Visitante: % de tiro: promedio de los 10 partidos anteriores |
| `AWAY_FG3_PCT_L5` | Visitante: % de triples: promedio de los 5 partidos anteriores |
| `AWAY_FG3_PCT_L10` | Visitante: % de triples: promedio de los 10 partidos anteriores |
| `AWAY_OREB_L5` | Visitante: rebotes ofensivos: promedio de los 5 partidos anteriores |
| `AWAY_OREB_L10` | Visitante: rebotes ofensivos: promedio de los 10 partidos anteriores |
| `AWAY_DREB_L5` | Visitante: rebotes defensivos: promedio de los 5 partidos anteriores |
| `AWAY_DREB_L10` | Visitante: rebotes defensivos: promedio de los 10 partidos anteriores |
| `AWAY_REB_L5` | Visitante: rebotes: promedio de los 5 partidos anteriores |
| `AWAY_REB_L10` | Visitante: rebotes: promedio de los 10 partidos anteriores |
| `AWAY_AST_L5` | Visitante: asistencias: promedio de los 5 partidos anteriores |
| `AWAY_AST_L10` | Visitante: asistencias: promedio de los 10 partidos anteriores |
| `AWAY_TOV_L5` | Visitante: pérdidas: promedio de los 5 partidos anteriores |
| `AWAY_TOV_L10` | Visitante: pérdidas: promedio de los 10 partidos anteriores |
| `AWAY_PLUS_MINUS_L5` | Visitante: +/-: promedio de los 5 partidos anteriores |
| `AWAY_PLUS_MINUS_L10` | Visitante: +/-: promedio de los 10 partidos anteriores |
| `AWAY_WIN_L5` | Visitante: % de victorias: promedio de los 5 partidos anteriores |
| `AWAY_WIN_L10` | Visitante: % de victorias: promedio de los 10 partidos anteriores |
| `AWAY_OPP_FG_PCT_L5` | Visitante: % de tiro permitido: promedio de los 5 partidos anteriores |
| `AWAY_OPP_FG_PCT_L10` | Visitante: % de tiro permitido: promedio de los 10 partidos anteriores |
| `AWAY_PTS_SEASON` | Visitante: puntos: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `AWAY_OPP_PTS_SEASON` | Visitante: puntos permitidos: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `AWAY_FG_PCT_SEASON` | Visitante: % de tiro: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `AWAY_FG3_PCT_SEASON` | Visitante: % de triples: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `AWAY_REB_SEASON` | Visitante: rebotes: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `AWAY_AST_SEASON` | Visitante: asistencias: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `AWAY_TOV_SEASON` | Visitante: pérdidas: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `AWAY_PLUS_MINUS_SEASON` | Visitante: +/-: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `AWAY_WIN_SEASON` | Visitante: % de victorias: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `AWAY_GAMES_PLAYED_SEASON` | Visitante: partidos jugados en la temporada |
| `DIFF_PTS_L10` | Diferencia local - visitante: puntos: promedio de los 10 partidos anteriores |
| `DIFF_OPP_PTS_L10` | Diferencia local - visitante: puntos permitidos: promedio de los 10 partidos anteriores |
| `DIFF_PLUS_MINUS_L10` | Diferencia local - visitante: +/-: promedio de los 10 partidos anteriores |
| `DIFF_WIN_L10` | Diferencia local - visitante: % de victorias: promedio de los 10 partidos anteriores |
| `DIFF_FG_PCT_L10` | Diferencia local - visitante: % de tiro: promedio de los 10 partidos anteriores |
| `DIFF_PTS_SEASON` | Diferencia local - visitante: puntos: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `DIFF_OPP_PTS_SEASON` | Diferencia local - visitante: puntos permitidos: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `DIFF_PLUS_MINUS_SEASON` | Diferencia local - visitante: +/-: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `DIFF_WIN_SEASON` | Diferencia local - visitante: % de victorias: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |

### Modelo de jugadores: 55 variables

Objetivos: `Y_PTS` (puntos del jugador en el partido), `Y_REB` (rebotes del jugador), `Y_AST` (asistencias del jugador), `Y_PRA` (PTS+REB+AST del jugador), `Y_MIN` (minutos del jugador (no se usa como objetivo final)).

| Variable | Descripción |
|---|---|
| `PTS_L5` | puntos: promedio de los 5 partidos anteriores |
| `PTS_L10` | puntos: promedio de los 10 partidos anteriores |
| `REB_L5` | rebotes: promedio de los 5 partidos anteriores |
| `REB_L10` | rebotes: promedio de los 10 partidos anteriores |
| `AST_L5` | asistencias: promedio de los 5 partidos anteriores |
| `AST_L10` | asistencias: promedio de los 10 partidos anteriores |
| `PRA_L5` | PTS+REB+AST: promedio de los 5 partidos anteriores |
| `PRA_L10` | PTS+REB+AST: promedio de los 10 partidos anteriores |
| `MIN_L5` | minutos: promedio de los 5 partidos anteriores |
| `MIN_L10` | minutos: promedio de los 10 partidos anteriores |
| `FGA_L5` | tiros intentados: promedio de los 5 partidos anteriores |
| `FGA_L10` | tiros intentados: promedio de los 10 partidos anteriores |
| `FG_PCT_L5` | % de tiro: promedio de los 5 partidos anteriores |
| `FG_PCT_L10` | % de tiro: promedio de los 10 partidos anteriores |
| `FG3A_L5` | triples intentados: promedio de los 5 partidos anteriores |
| `FG3A_L10` | triples intentados: promedio de los 10 partidos anteriores |
| `FG3_PCT_L5` | % de triples: promedio de los 5 partidos anteriores |
| `FG3_PCT_L10` | % de triples: promedio de los 10 partidos anteriores |
| `OREB_L5` | rebotes ofensivos: promedio de los 5 partidos anteriores |
| `OREB_L10` | rebotes ofensivos: promedio de los 10 partidos anteriores |
| `DREB_L5` | rebotes defensivos: promedio de los 5 partidos anteriores |
| `DREB_L10` | rebotes defensivos: promedio de los 10 partidos anteriores |
| `TOV_L5` | pérdidas: promedio de los 5 partidos anteriores |
| `TOV_L10` | pérdidas: promedio de los 10 partidos anteriores |
| `PTS_SEASON` | puntos: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `REB_SEASON` | rebotes: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `AST_SEASON` | asistencias: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `PRA_SEASON` | PTS+REB+AST: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `MIN_SEASON` | minutos: promedio de la temporada hasta el partido anterior, mezclado con la temporada previa (peso 10 partidos) |
| `PTS_VS_OPP` | puntos: promedio previo contra este rival |
| `REB_VS_OPP` | rebotes: promedio previo contra este rival |
| `AST_VS_OPP` | asistencias: promedio previo contra este rival |
| `PRA_VS_OPP` | PTS+REB+AST: promedio previo contra este rival |
| `VS_OPP_GAMES` | Partidos previos del jugador contra este rival |
| `PTS_SAME_VENUE` | puntos: promedio previo en el mismo tipo de sede |
| `REB_SAME_VENUE` | rebotes: promedio previo en el mismo tipo de sede |
| `AST_SAME_VENUE` | asistencias: promedio previo en el mismo tipo de sede |
| `PRA_SAME_VENUE` | PTS+REB+AST: promedio previo en el mismo tipo de sede |
| `MIN_SAME_VENUE` | minutos: promedio previo en el mismo tipo de sede |
| `PRIOR_GAMES` | Partidos previos del jugador en el historial |
| `PLAYER_DAYS_SINCE_LAST` | Días desde el partido anterior del jugador (tope 30) |
| `TEAM_PTS_L10` | Equipo del jugador: puntos: promedio de los 10 partidos anteriores |
| `TEAM_OPP_PTS_L10` | Equipo del jugador: puntos permitidos: promedio de los 10 partidos anteriores |
| `TEAM_OPP_FG_PCT_L10` | Equipo del jugador: % de tiro permitido: promedio de los 10 partidos anteriores |
| `TEAM_REB_L10` | Equipo del jugador: rebotes: promedio de los 10 partidos anteriores |
| `TEAM_AST_L10` | Equipo del jugador: asistencias: promedio de los 10 partidos anteriores |
| `TEAM_DAYS_SINCE_LAST` | Equipo del jugador: días de descanso |
| `TEAM_B2B` | Equipo del jugador: 1 si juega back-to-back |
| `OPPT_PTS_L10` | Equipo rival: puntos: promedio de los 10 partidos anteriores |
| `OPPT_OPP_PTS_L10` | Equipo rival: puntos permitidos: promedio de los 10 partidos anteriores |
| `OPPT_OPP_FG_PCT_L10` | Equipo rival: % de tiro permitido: promedio de los 10 partidos anteriores |
| `OPPT_REB_L10` | Equipo rival: rebotes: promedio de los 10 partidos anteriores |
| `OPPT_AST_L10` | Equipo rival: asistencias: promedio de los 10 partidos anteriores |
| `OPPT_DAYS_SINCE_LAST` | Equipo rival: días de descanso |
| `OPPT_B2B` | Equipo rival: 1 si juega back-to-back |

## 7.3 Base de datos PostgreSQL

### model_registry

| Columna | Tipo | Llave | Nulo |
|---|---|---|---|
| `model_id` | INTEGER | PK | no |
| `name` | VARCHAR(20) |  | no |
| `trained_at` | DATETIME |  | no |
| `sklearn_version` | VARCHAR(20) |  | sí |
| `algorithms` | JSON |  | sí |
| `seasons_trained` | JSON |  | sí |
| `artifact_path` | VARCHAR(200) |  | sí |
| `metrics` | JSON |  | sí |
| `is_active` | BOOLEAN |  | no |

### players

| Columna | Tipo | Llave | Nulo |
|---|---|---|---|
| `player_id` | BIGINT | PK | no |
| `full_name` | VARCHAR(80) |  | no |
| `search_name` | VARCHAR(80) |  | no |
| `first_name` | VARCHAR(40) |  | sí |
| `last_name` | VARCHAR(50) |  | sí |
| `is_active` | BOOLEAN |  | sí |

### teams

| Columna | Tipo | Llave | Nulo |
|---|---|---|---|
| `team_id` | BIGINT | PK | no |
| `abbreviation` | VARCHAR(5) |  | no |
| `full_name` | VARCHAR(60) |  | no |
| `nickname` | VARCHAR(40) |  | no |
| `city` | VARCHAR(40) |  | sí |
| `state` | VARCHAR(40) |  | sí |
| `year_founded` | SMALLINT |  | sí |

### evaluations

| Columna | Tipo | Llave | Nulo |
|---|---|---|---|
| `evaluation_id` | INTEGER | PK | no |
| `model_id` | INTEGER | → `model_registry.model_id` | no |
| `split` | VARCHAR(12) |  | no |
| `target` | VARCHAR(40) |  | no |
| `metric` | VARCHAR(80) |  | no |
| `value` | FLOAT |  | no |
| `n` | INTEGER |  | sí |
| `computed_at` | DATETIME |  | no |

### games

| Columna | Tipo | Llave | Nulo |
|---|---|---|---|
| `game_id` | VARCHAR(12) | PK | no |
| `game_date` | DATE |  | no |
| `season` | VARCHAR(7) |  | no |
| `season_type` | VARCHAR(20) |  | no |
| `status` | VARCHAR(10) |  | no |
| `home_team_id` | BIGINT | → `teams.team_id` | no |
| `away_team_id` | BIGINT | → `teams.team_id` | no |
| `home_pts` | SMALLINT |  | sí |
| `away_pts` | SMALLINT |  | sí |
| `game_time_utc` | DATETIME |  | sí |
| `arena` | VARCHAR(80) |  | sí |
| `is_neutral` | BOOLEAN |  | no |

### prediction_runs

| Columna | Tipo | Llave | Nulo |
|---|---|---|---|
| `run_id` | INTEGER | PK | no |
| `generated_at` | DATETIME |  | no |
| `season` | VARCHAR(7) |  | no |
| `data_as_of` | DATE |  | no |
| `window_start` | DATE |  | sí |
| `window_days` | SMALLINT |  | sí |
| `game_model_id` | INTEGER | → `model_registry.model_id` | sí |
| `player_model_id` | INTEGER | → `model_registry.model_id` | sí |
| `disclaimer` | TEXT |  | no |
| `meta` | JSON |  | sí |

### game_predictions

| Columna | Tipo | Llave | Nulo |
|---|---|---|---|
| `run_id` | INTEGER | PK | no |
| `game_id` | VARCHAR(12) | PK | no |
| `p_home_win` | FLOAT |  | no |
| `confidence` | VARCHAR(10) |  | no |
| `confidence_hist_accuracy` | FLOAT |  | sí |
| `margin_pred` | FLOAT |  | no |
| `total_pred` | FLOAT |  | no |
| `home_days_rest` | SMALLINT |  | sí |
| `away_days_rest` | SMALLINT |  | sí |

### player_game_stats

| Columna | Tipo | Llave | Nulo |
|---|---|---|---|
| `game_id` | VARCHAR(12) | PK | no |
| `player_id` | BIGINT | PK | no |
| `team_id` | BIGINT | → `teams.team_id` | no |
| `minutes` | FLOAT |  | sí |
| `is_outlier` | BOOLEAN |  | no |
| `pra` | SMALLINT |  | sí |
| `fgm` | SMALLINT |  | sí |
| `fga` | SMALLINT |  | sí |
| `fg_pct` | FLOAT |  | sí |
| `fg3m` | SMALLINT |  | sí |
| `fg3a` | SMALLINT |  | sí |
| `fg3_pct` | FLOAT |  | sí |
| `ftm` | SMALLINT |  | sí |
| `fta` | SMALLINT |  | sí |
| `ft_pct` | FLOAT |  | sí |
| `oreb` | SMALLINT |  | sí |
| `dreb` | SMALLINT |  | sí |
| `reb` | SMALLINT |  | sí |
| `ast` | SMALLINT |  | sí |
| `stl` | SMALLINT |  | sí |
| `blk` | SMALLINT |  | sí |
| `tov` | SMALLINT |  | sí |
| `pf` | SMALLINT |  | sí |
| `pts` | SMALLINT |  | sí |
| `plus_minus` | SMALLINT |  | sí |

### player_predictions

| Columna | Tipo | Llave | Nulo |
|---|---|---|---|
| `run_id` | INTEGER | PK | no |
| `game_id` | VARCHAR(12) | PK | no |
| `player_id` | BIGINT | PK | no |
| `stat` | VARCHAR(3) | PK | no |
| `team_id` | BIGINT | → `teams.team_id` | no |
| `pred` | FLOAT |  | no |
| `q10` | FLOAT |  | no |
| `q50` | FLOAT |  | no |
| `q90` | FLOAT |  | no |
| `line` | FLOAT |  | no |
| `p_over` | FLOAT |  | no |
| `p_under` | FLOAT |  | no |

### team_game_stats

| Columna | Tipo | Llave | Nulo |
|---|---|---|---|
| `game_id` | VARCHAR(12) | PK | no |
| `team_id` | BIGINT | PK | no |
| `is_home` | BOOLEAN |  | no |
| `win` | BOOLEAN |  | no |
| `minutes` | SMALLINT |  | no |
| `days_since_last` | SMALLINT |  | sí |
| `b2b` | BOOLEAN |  | sí |
| `fgm` | SMALLINT |  | sí |
| `fga` | SMALLINT |  | sí |
| `fg_pct` | FLOAT |  | sí |
| `fg3m` | SMALLINT |  | sí |
| `fg3a` | SMALLINT |  | sí |
| `fg3_pct` | FLOAT |  | sí |
| `ftm` | SMALLINT |  | sí |
| `fta` | SMALLINT |  | sí |
| `ft_pct` | FLOAT |  | sí |
| `oreb` | SMALLINT |  | sí |
| `dreb` | SMALLINT |  | sí |
| `reb` | SMALLINT |  | sí |
| `ast` | SMALLINT |  | sí |
| `stl` | SMALLINT |  | sí |
| `blk` | SMALLINT |  | sí |
| `tov` | SMALLINT |  | sí |
| `pf` | SMALLINT |  | sí |
| `pts` | SMALLINT |  | sí |
| `plus_minus` | SMALLINT |  | sí |

