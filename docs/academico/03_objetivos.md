# 3. Objetivos

## Objetivo general

Desarrollar y desplegar en AWS EC2 una plataforma web, **NBA Predict Analytics**, que consulte partidos de la
NBA, analice equipos y jugadores, prediga resultados de partidos y estime puntos, rebotes, asistencias y PRA. La
plataforma también calcula probabilidades estadísticas individuales. Para ello usa modelos de Machine Learning
entrenados con datos históricos reales, validados temporalmente y presentados con su incertidumbre.

## Objetivos específicos

| # | Objetivo específico | Cómo se cumple |
|---|---|---|
| 1 | Construir un proceso ETL reproducible con datos públicos de NBA.com | `etl/extract.py`, `transform.py`, `features.py` y `load.py`: 14,457 partidos y 306,894 registros de jugadores (2015-16 a 2026-27) |
| 2 | Diseñar variables predictivas sin fuga de información | 83 variables de partido y 55 de jugador, todas con partidos anteriores (`shift(1)`), verificadas con pruebas automáticas |
| 3 | Entrenar y comparar algoritmos para partidos y jugadores | 5 clasificadores y 3 regresores para partidos, y 3 regresores para jugadores; selección en validación (2023-24) |
| 4 | Evaluar en temporadas nunca vistas contra referencias ingenuas | Test 2024-25 y 2025-26: accuracy 0.679 frente a 0.549 de "siempre local"; RMSE de PTS 6.19 frente a 6.37 del promedio de los últimos 10 |
| 5 | Producir probabilidades calibradas para líneas personalizadas | Binomial Negativa con dispersión por nivel y recalibración G; cobertura PIT del 80% entre 0.79 y 0.81 en test |
| 6 | Almacenar datos, predicciones y métricas en un Data Warehouse | PostgreSQL con 10 tablas, carga incremental idempotente y evaluación *live* de las predicciones pasadas |
| 7 | Exponer los resultados mediante una API REST documentada | FastAPI con 17 endpoints, Swagger en `/docs` y errores claros (404, 422, 503) |
| 8 | Ofrecer un dashboard interactivo y accesible | Streamlit con 5 secciones: dashboard, partidos, jugadores, calculadora y evaluación |
| 9 | Desplegar en AWS dentro de un presupuesto de 40 USD | Una EC2 y S3, con systemd y Nginx; ~0.10 USD por hora de uso |
| 10 | Documentar el proyecto y su reproducibilidad | 17 entregables, manuales, guía de errores y pruebas automáticas |
