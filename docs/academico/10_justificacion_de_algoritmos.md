# 10. Justificación de algoritmos

## Criterio general

Se compararon algoritmos de complejidad creciente, desde lineales hasta ensambles de árboles, siempre contra
referencias ingenuas. El ganador se eligió **en validación (2023-24)** y se evaluó **una sola vez en test**.

Ante un desempeño parecido, se prefirió el modelo más simple y mejor calibrado: las probabilidades se publican,
así que su calidad importa más que unas décimas de accuracy.

## Partidos

| Objetivo | Candidatos | Elegido | Por qué |
|---|---|---|---|
| Victoria local (probabilidad) | Regresión logística, Random Forest, Gradient Boosting, HistGradientBoosting, y "margen + Normal" (probabilidad derivada del margen predicho) | **Regresión logística + Platt** | El mejor Brier en validación (0.2111), igualado en ROC-AUC por "margen + Normal". Los ensambles de árboles no mejoraron: con unas 9,500 filas de entrenamiento y variables que ya son promedios (casi lineales), la complejidad extra solo agrega varianza. Es interpretable y estable |
| Margen | Ridge, Random Forest, HistGradientBoosting | **Ridge** (α = 50) | MAE en validación de 11.07 frente a 11.07 y 11.11: empate práctico, y se elige el más simple. La regularización controla la colinealidad entre los promedios L5, L10 y de temporada |
| Total de puntos | Ridge, Random Forest, HistGradientBoosting | **Ridge** | El mejor MAE en validación (14.84). El total depende del ritmo y del acierto de una noche, poco predecibles (R² bajo con cualquier algoritmo) |

- **Calibración de Platt.** Se ajusta con validación y se reajusta con validación más test para producción. En
  test su Brier (0.2086) quedó prácticamente igual al del modelo sin calibrar (0.2082): la regresión logística
  ya venía bien calibrada.
- **Marcador estimado.** Se deriva de forma coherente con las predicciones de margen y total:
  local = (total + margen) / 2 y visitante = (total − margen) / 2.

## Jugadores

| Objetivo | Candidatos | Elegido | Por qué |
|---|---|---|---|
| PTS, REB, AST | Random Forest, Gradient Boosting, HistGradientBoosting | **HistGradientBoosting** | El mejor en los tres objetivos en validación (por ejemplo, PTS: RMSE 6.152 frente a 6.176 y 6.179). Con cientos de miles de filas, la versión por histogramas es mucho más rápida, maneja nulos sin imputar y captura interacciones (minutos × rival × descanso) |
| PRA | Modelo propio o suma | **Suma PTS + REB + AST** | Es coherente por construcción: el PRA mostrado siempre es la suma de las tres proyecciones |

**Filtros de dominio:** al menos 5 partidos previos y al menos 10 minutos de promedio en los últimos 10. Fuera
de ese rango, el historial no basta para predecir de forma confiable.

## Probabilidades de líneas (jugadores)

| Decisión | Alternativa descartada | Motivo |
|---|---|---|
| **Binomial Negativa** | Normal o Poisson | Son conteos enteros no negativos con sobredispersión. La Normal da probabilidades a valores negativos y la Poisson subestima la varianza |
| **α por nivel de la media** (8 tramos, interpolación log-log) | Un solo α global | Con α global la cobertura del 80% por quintil de PTS iba de 0.56 a 0.86 |
| **Recalibración G del PIT** | Dejar la NB sin corregir | La NB ata varianza y asimetría, y P(superar) quedaba unos 0.04 baja en todas las líneas. G corrige la forma sin tocar la media: el ECE de PTS bajó de 0.036 a 0.017 |
| **Monte Carlo con cópula gaussiana** para PRA | Sumar varianzas como si fueran independientes | PTS, REB y AST están correlacionados positivamente; ignorarlo produce intervalos demasiado estrechos |

Todas las curvas (α por nivel, G y correlaciones) se ajustan **solo con validación**.

## Referencias ingenuas usadas

- **Partidos:** "siempre gana el local" (accuracy 0.549 en test) y "margen o total promedio de entrenamiento".
- **Jugadores:** el promedio de los últimos 10 partidos y el promedio de la temporada.
- **Probabilidades:** la *climatología*, es decir, predecir siempre la frecuencia base de superar la línea.

Las cifras completas están en el documento 11.
