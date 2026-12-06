# 14. Manual de usuario

## Acceso

- **Plataforma publicada:** `http://<IP-pública-de-la-EC2>/`. La IP la da quien administra la instancia;
  cambia cada vez que se enciende.
- **Local:** `http://127.0.0.1:8501` (con la API en `http://127.0.0.1:8000`).

El menú lateral tiene cinco secciones. En todas las que muestran predicciones aparecen al pie la **fecha de
generación**, la **temporada**, la **fecha de los datos** y la advertencia de incertidumbre.

> Las probabilidades son estimaciones estadísticas, no certezas ni recomendaciones de apuesta. No se modelan
> lesiones ni bajas de último minuto. No multipliques probabilidades de varias selecciones: están correlacionadas.

## 1. Dashboard

![Dashboard](../img/01_dashboard.png)

- Elige la fecha inicial (**Desde**) y cuántos **Días** mostrar.
- Los indicadores de arriba resumen la selección: número de partidos, cuántos tienen confianza alta, la
  probabilidad media del favorito y la fecha de los datos.
- Cada tarjeta muestra:
  - la hora (CDMX) y la sede;
  - los equipos identificados por su abreviatura;
  - la **probabilidad de victoria** de cada uno: barra azul para el local, naranja para el visitante;
  - el **marcador estimado**;
  - el **nivel de confianza**.
- **Niveles de confianza.**
  - **Alta:** el favorito tiene 70% o más. En test, el favorito acertó el **79%** de las veces.
  - **Media:** el favorito tiene menos de 70%. Acertó el **60%**.
  - Ningún nivel es una garantía.

## 2. Partidos

![Partidos](../img/02_partidos.png)

- Elige un partido. Verás:
  - la probabilidad de cada equipo;
  - los puntos proyectados;
  - el **margen** (positivo significa que gana el local) y el **total** proyectados;
  - el descanso de cada equipo.
- **Comparación de los últimos 10 partidos:** puntos anotados y permitidos, % de campo y de triples, rebotes,
  asistencias, pérdidas y % de victorias. Debajo, la tendencia de puntos.
- El total y el marcador tienen mucha incertidumbre: el error medio del total es de unos 15 puntos.

## 3. Jugadores

![Jugadores](../img/03_jugadores.png)

1. Escribe el nombre en **Buscar jugador**. Funciona sin acentos ("jokic" encuentra "Jokić").
2. Elige al jugador y el **partido**: uno del calendario o un **partido hipotético** (rival, sede y fecha).
3. Para PTS, REB, AST y PRA verás:
   - la **proyección**;
   - el **rango probable** (del percentil 10 al 90: en 8 de cada 10 partidos el valor debería caer dentro);
   - la probabilidad de superar la línea por defecto (la proyección redondeada a X.5).
4. La gráfica compara la proyección (azul, con su rango) con los promedios de los últimos 5, los últimos 10 y la
   temporada (gris). Más abajo aparecen sus últimos 15 partidos.

Si el jugador tiene menos de 5 partidos previos o promedia menos de 10 minutos, el sistema explica por qué no
puede proyectarlo.

## 4. Calculadora de probabilidades

![Calculadora](../img/04_calculadora.png)

1. Elige el jugador y el partido, igual que en *Jugadores*.
2. Elige la **estadística**: Puntos, Rebotes, Asistencias o PTS+REB+AST.
3. Escribe o ajusta la **línea**.
4. Resultado:
   - **P(superar)** y **P(por debajo)**. Con una línea entera (por ejemplo, 25) también aparece
     **P(exactamente 25)**.
   - El histograma muestra la distribución completa: en naranja los valores por debajo de la línea y en azul
     los que la superan. "Ver tabla" muestra los valores exactos.

## 5. Evaluación del modelo

![Evaluación](../img/05_evaluacion.png)

- **Partidos:**
  - métricas en temporadas nunca vistas por el modelo, comparadas con "siempre gana el local";
  - curva de **calibración**: si los puntos siguen la diagonal, las probabilidades significan lo que dicen;
  - gráfica de predicho frente a real y evolución mensual.
- **Jugadores:** error por estadística frente al promedio de los últimos 10, cobertura del rango y calibración
  de las líneas.
- **Seguimiento live:** predicciones publicadas comparadas con los resultados reales de esta temporada. Con
  pocos partidos, las cifras todavía no son concluyentes.

## API (usuarios técnicos)

La documentación interactiva está en `http://<IP>/api/docs` (en local, `http://127.0.0.1:8000/docs`). Desde
ahí se puede probar cada endpoint con *Try it out*. Referencia completa en el documento 15.
