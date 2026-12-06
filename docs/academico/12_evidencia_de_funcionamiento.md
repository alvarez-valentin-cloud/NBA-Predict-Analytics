# 12. Evidencia de funcionamiento

Evidencias obtenidas el 6 de diciembre de 2026 con datos reales hasta el 5 de diciembre de 2026 (temporada
2026-27). Las capturas son de la plataforma desplegada en AWS EC2 (ver también el documento 16).

## 12.1 Dashboard

| Vista | Captura |
|---|---|
| Dashboard: próximos partidos con probabilidad, marcador estimado y nivel de confianza con su acierto histórico | ![Dashboard](../img/01_dashboard.png) |
| Análisis de partidos: comparación de los últimos 10 partidos y tendencia | ![Partidos](../img/02_partidos.png) |
| Análisis de jugadores: proyección con rango del 10% al 90% frente a los últimos 5, últimos 10 y la temporada | ![Jugadores](../img/03_jugadores.png) |
| Calculadora: línea editable, P(superar) y P(por debajo), con el histograma por zonas | ![Calculadora](../img/04_calculadora.png) |
| Evaluación del modelo: métricas de test, calibración y predicho frente a real | ![Evaluación](../img/05_evaluacion.png) |
| API: documentación interactiva (Swagger) | ![Swagger](../img/06_api_swagger.png) |

Todas las vistas con predicciones muestran la fecha de generación, la temporada, la fecha de los datos y la
advertencia: *"Proyecciones estadísticas con fines educativos. No son certezas ni recomendaciones de apuesta."*

## 12.2 Pruebas automáticas

```
python -m pytest -q
59 passed
```

| Archivo | Qué verifica |
|---|---|
| `tests/test_no_leakage.py` | Al cambiar el resultado de un partido, sus propias variables no cambian; la partición es temporal; los promedios móviles coinciden con un cálculo manual |
| `tests/test_transform.py` | Se descartan los partidos en curso; en sede neutral se usa el local designado del calendario |
| `tests/test_dispersion.py` | α por nivel, recalibración G y coherencia de las distribuciones |
| `tests/test_inference.py` | La inferencia usa las mismas variables que el ETL y no usa datos del futuro |
| `tests/test_database.py` | Carga idempotente; evaluación live solo con corridas anteriores al partido (si se cambia `<` por `<=`, la prueba falla) |
| `tests/test_api.py` | Endpoints, validaciones y errores 404, 422 y 503 |
| `tests/test_frontend.py` | Cada vista del dashboard se ejecuta sin errores y muestra la advertencia |
| `tests/test_integration.py` | Ciclo completo de dos días: predicción, base de datos, API, llegada de resultados y evaluación live; recarga en caliente; rutina diaria |
| `tests/test_deploy.py` | La sincronización con S3 baja solo lo que cambió; coherencia de systemd y Nginx; scripts con LF; sin secretos |

## 12.3 Rutina diaria real (`python -m scripts.daily`)

```
Resumen de la rutina diaria:
  extract   ok       10.0 s
  etl       ok        5.6 s
  schedule  ok        3.7 s
  predict   ok       25.0 s
  database  ok        4.4 s
```

Ese día se predijeron 13 partidos (6 al 8 de diciembre) y 309 jugadores. Se descartaron 46 por no ser de
rotación o por tener poco historial.

## 12.4 Coherencia entre componentes

- **Lote y API dan el mismo resultado.** La predicción guardada por la rutina diaria y la que calcula la API a
  pedido coinciden exactamente: HOU-PHX, P(local) = 0.79130; Booker, 24.30 puntos proyectados. Una prueba de
  integración lo comprueba en cada ejecución.
- **Inferencia y ETL coinciden.** Cortando el historial al 27-nov-2026, las variables calculadas para inferencia
  coinciden con las del ETL (diferencia máxima 1e-16).
- **La base coincide con los Parquet.** Los totales de PTS (3,193,650 al momento de la verificación) y de PRA
  fueron idénticos en PostgreSQL y en los archivos Parquet.

## 12.5 Evaluación live (predicciones publicadas frente a resultados)

El seguimiento empezó el 5 de diciembre de 2026. Al 6 de diciembre:

| Modelo | Métrica | Valor | Casos |
|---|---|---|---|
| Partidos | Accuracy | 0.000 | 1 |
| Jugadores (PTS) | MAE / cobertura 10%-90% | 3.77 / 0.95 | 21 |
| Jugadores (PRA) | MAE / cobertura 10%-90% | 4.47 / 0.86 | 21 |
| Jugadores | Predicho pero no jugó | 8.7% | 23 |

> Con 1 partido y 21 jugadores **estas cifras no son concluyentes**. Se muestran como evidencia de que el
> seguimiento funciona, no como medida de desempeño. Las métricas válidas son las de test (documento 11). La
> tabla se actualiza sola en la sección *Evaluación del modelo → seguimiento live* conforme se juegan partidos.

## 12.6 Latencia medida (PC local)

| Operación | Tiempo |
|---|---|
| Consultas GET (equipos, partidos, métricas) | 5 a 20 ms |
| Búsqueda de jugadores | ~170 ms |
| Predicción a pedido (partido o jugador) | 0.2 a 0.25 s |
| Predicción de partido en la EC2, medida desde internet | ~0.5 s |
