# 11. Evaluación de modelos

> Generado automáticamente con `python -m scripts.build_docs` el 2026-12-06 01:22 a partir de los archivos del proyecto. No editar a mano.

Modelos entrenados el 2026-12-06 (partidos) y 2026-12-06 (jugadores) con scikit-learn 1.9.1. Partición temporal: **train** 2015-16 a 2022-23, **validación** 2023-24 (selección de algoritmo y calibración), **test** 2024-25 y 2025-26 (evaluación final, nunca vista). Solo temporada regular.

## 11.1 Partidos: selección en validación (2023-24)

Victoria local (criterio de selección: Brier, porque se publican probabilidades):

| Algoritmo | Accuracy | ROC-AUC | Brier | Log loss |
|---|---|---|---|---|
| logistic_regression | 0.640 | 0.725 | 0.2111 | 0.6090 |
| random_forest | 0.633 | 0.716 | 0.2143 | 0.6170 |
| gradient_boosting | 0.641 | 0.708 | 0.2169 | 0.6226 |
| hist_gradient_boosting | 0.641 | 0.713 | 0.2153 | 0.6195 |
| margin_normal | 0.646 | 0.725 | 0.2123 | 0.6127 |
| *Referencia: siempre gana el local* | 0.543 | 0.500 | 0.2489 | 0.6910 |

Margen:

| Algoritmo | MAE | RMSE | R² |
|---|---|---|---|
| ridge | 11.07 | 14.16 | 0.180 |
| random_forest | 11.07 | 14.19 | 0.177 |
| hist_gradient_boosting | 11.11 | 14.22 | 0.173 |

Total de puntos:

| Algoritmo | MAE | RMSE | R² |
|---|---|---|---|
| ridge | 14.84 | 18.52 | 0.165 |
| random_forest | 15.05 | 18.83 | 0.137 |
| hist_gradient_boosting | 14.89 | 18.66 | 0.152 |

Seleccionados: win = **logistic_regression**, MARGIN = **ridge**, TOTAL = **ridge**.

## 11.2 Partidos: resultado en test (2,460 partidos nunca vistos)

| Victoria local | Accuracy | Precisión | Recall | F1 | ROC-AUC | Brier |
|---|---|---|---|---|---|---|
| Modelo calibrado (Platt), el publicado | 0.679 | 0.699 | 0.731 | 0.714 | 0.730 | 0.2086 |
| Modelo sin calibrar | 0.673 | 0.680 | 0.765 | 0.720 | 0.730 | 0.2082 |
| Referencia: siempre local | 0.549 | 0.549 | 1.000 | 0.709 | 0.500 | 0.2481 |

| Objetivo | MAE | RMSE | R² | MAE de referencia (promedio) |
|---|---|---|---|---|
| Margen | 11.20 | 14.32 | 0.213 | 12.85 |
| Total | 15.11 | 18.92 | 0.097 | 18.01 |
| Puntos del local | 9.54 | 11.95 | 0.128 | — |
| Puntos del visitante | 9.37 | 11.78 | 0.158 | — |

Calibración en test (probabilidad predicha frente a frecuencia observada de victoria local):

| Tramo | Partidos | Predicho | Observado |
|---|---|---|---|
| (-0.001, 0.1] | 24 | 7.4% | 4.2% |
| (0.1, 0.2] | 147 | 15.9% | 19.0% |
| (0.2, 0.3] | 239 | 25.3% | 27.2% |
| (0.3, 0.4] | 308 | 35.0% | 42.5% |
| (0.4, 0.5] | 330 | 45.0% | 42.1% |
| (0.5, 0.6] | 394 | 55.0% | 59.9% |
| (0.6, 0.7] | 382 | 65.0% | 63.1% |
| (0.7, 0.8] | 332 | 74.8% | 79.8% |
| (0.8, 0.9] | 248 | 84.3% | 78.2% |
| (0.9, 1.0] | 56 | 92.3% | 91.1% |

Niveles de confianza publicados en el dashboard (acierto histórico en test):

| Nivel | Partidos | Acierto |
|---|---|---|
| media (favorito < 70%) | 1414 | 59.8% |
| alta (favorito ≥ 70%) | 1046 | 79.0% |

## 11.3 Jugadores: selección en validación (2023-24)

| Objetivo | Algoritmo | MAE | RMSE | R² |
|---|---|---|---|---|
| PTS | random_forest | 4.789 | 6.176 | 0.526 |
| PTS | gradient_boosting | 4.783 | 6.179 | 0.526 |
| PTS | hist_gradient_boosting | 4.762 | 6.152 | 0.530 |
| REB | random_forest | 1.954 | 2.551 | 0.465 |
| REB | gradient_boosting | 1.945 | 2.544 | 0.468 |
| REB | hist_gradient_boosting | 1.932 | 2.537 | 0.471 |
| AST | random_forest | 1.422 | 1.910 | 0.508 |
| AST | gradient_boosting | 1.426 | 1.916 | 0.505 |
| AST | hist_gradient_boosting | 1.414 | 1.902 | 0.512 |

Seleccionados: PTS = **hist_gradient_boosting**, REB = **hist_gradient_boosting**, AST = **hist_gradient_boosting** (PRA = suma de las tres proyecciones).

## 11.4 Jugadores: resultado en test

| Objetivo | MAE | RMSE | R² | RMSE prom. últimos 10 | RMSE prom. temporada |
|---|---|---|---|---|---|
| PTS | 4.79 | 6.19 | 0.493 | 6.37 | 6.37 |
| REB | 1.95 | 2.55 | 0.437 | 2.64 | 2.61 |
| AST | 1.40 | 1.88 | 0.490 | 1.95 | 1.93 |
| PRA | 6.24 | 7.96 | 0.550 | 8.23 | 8.32 |

Probabilidades de líneas X.5 (distribución Binomial Negativa con dispersión por nivel y recalibración G; PRA por Monte Carlo con cópula gaussiana). Brier: menor es mejor; *climatología* = predecir siempre la frecuencia base. Cobertura PIT del intervalo 10%-90%: la meta es 0.80.

| Estadística | Casos | Brier | Brier climatología | ECE | Cobertura PIT 80% |
|---|---|---|---|---|---|
| PTS | 138,969 | 0.2339 | 0.2488 | 0.0174 | 0.796 |
| REB | 138,969 | 0.2335 | 0.2479 | 0.0028 | 0.797 |
| AST | 138,969 | 0.2336 | 0.2469 | 0.0028 | 0.806 |
| PRA | 6,000 | 0.2270 | 0.2496 | 0.0234 | 0.794 |

