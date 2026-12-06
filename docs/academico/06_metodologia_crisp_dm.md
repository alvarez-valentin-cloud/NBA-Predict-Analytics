# 6. Metodología CRISP-DM

El proyecto siguió las seis fases de CRISP-DM, organizadas en 10 fases de trabajo verificadas una por una.

```
 Comprensión del negocio ─> Comprensión de los datos ─> Preparación ─> Modelado ─> Evaluación ─> Despliegue
          ^                                                  ^             |
          └──────────────────── iteraciones ──────────────────┴─────────────┘
```

## 6.1 Comprensión del negocio (Fase 1 de trabajo)

- **Necesidad.** Predicciones de partidos y de jugadores comprensibles y honestas sobre su incertidumbre, para
  uso educativo.
- **Criterios de éxito.**
  - superar referencias ingenuas en temporadas nunca vistas;
  - probabilidades calibradas, con un Brier menor que el de referencia y una cobertura PIT cercana a 0.80;
  - costo menor a 40 USD;
  - plataforma funcionando en EC2.
- **Restricciones.** Sin APIs de pago, sin servicios caros de AWS, sin fuga de datos y sin presentar
  predicciones como certezas.

## 6.2 Comprensión de los datos (Fase 2)

- **Fuente.** NBA.com mediante `nba_api`: `leaguegamelog` a nivel de equipo y de jugador, y `scheduleleaguev2`
  para el calendario.
- **Volumen.** 28,914 registros de equipo-partido (14,457 partidos) y 308,147 registros crudos de
  jugador-partido, de 2015-16 a 2026-27.
- **Hallazgos.**
  - Los partidos en sede neutral (México, París, Las Vegas) aparecen con "@" para ambos equipos.
  - Los partidos en curso al extraer llegan con estadísticas parciales.
  - 1,253 registros de jugadores tienen 0 minutos o datos faltantes.
  - Hay temporadas acortadas: 2019-20 tiene 1,142 partidos y 2020-21 tiene 1,165, frente a unos 1,312 en las
    temporadas normales.

## 6.3 Preparación de los datos (Fase 3)

Limpieza, validación de consistencia, marcado de atípicos sin eliminarlos (7,650 marcados) e ingeniería de 83 y
55 variables con partidos anteriores. Partición temporal:

| Conjunto | Temporadas | Uso |
|---|---|---|
| Train | 2015-16 a 2022-23 | Ajuste de modelos |
| Validación | 2023-24 | Selección de algoritmo, calibración de Platt, dispersión y recalibración G |
| Test | 2024-25 y 2025-26 | Evaluación final, una sola vez |
| Live | 2026-27 (en curso) | Seguimiento de las predicciones publicadas |

Detalle en el documento 9 (ETL) y en el diccionario de datos (documento 7).

## 6.4 Modelado (Fase 4)

- **Partidos.** Se comparan 5 métodos para la victoria y 3 regresores para el margen y el total.
- **Jugadores.** Se comparan 3 regresores para PTS, REB y AST; PRA es la suma de las tres proyecciones.
- **Probabilidades.**
  - Partidos: calibración de Platt.
  - Jugadores: Binomial Negativa con α por nivel, recalibración G y Monte Carlo con cópula para PRA.
- **Modelo de producción.** Una vez evaluado, se reajusta con todos los partidos jugados, incluida la temporada
  en curso, para predecir los partidos futuros. Esto no altera las métricas oficiales.

Detalle en el documento 10.

## 6.5 Evaluación (Fase 4 y seguimiento live)

- **Test** (2,460 partidos y 46,323 actuaciones de jugadores, nunca vistos):
  - accuracy de 0.679 frente a 0.549 de la referencia;
  - Brier de 0.2086 frente a 0.2481;
  - cobertura PIT entre 0.794 y 0.806.
- **Evaluación live.** Cada predicción publicada se compara con el resultado real, usando solo las corridas
  generadas antes del partido.

Detalle en el documento 11.

## 6.6 Despliegue (Fases 4b a 9)

1. Inferencia diaria con el calendario.
2. PostgreSQL como Data Warehouse.
3. API REST con FastAPI.
4. Dashboard en Streamlit.
5. Rutina diaria automatizada y pruebas de integración.
6. Despliegue en AWS EC2 con S3, systemd y Nginx.

Detalle en los documentos 8, 13 y 16.

## Iteraciones relevantes

| Hallazgo durante la evaluación | Regreso a la fase | Cambio |
|---|---|---|
| Intervalos de PTS demasiado estrechos en jugadores de pocos puntos (cobertura por quintil de 0.56 a 0.86) | Modelado | Dispersión α por nivel de la media |
| P(superar) unos 4 puntos porcentuales baja en todas las líneas (ECE de PTS 0.036) | Modelado | Recalibración G del PIT: el ECE bajó a 0.017 |
| 11 partidos en sede neutral descartados | Preparación | Local designado tomado del calendario oficial; reentrenamiento |
| La variable de temporada mezcla la temporada previa (útil para el modelo, confusa al mostrarla) | Despliegue | El dashboard muestra el promedio simple; el modelo no cambia |
