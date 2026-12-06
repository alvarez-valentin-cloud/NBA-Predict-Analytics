# 5. Marco teórico

## 5.1 Aprendizaje automático supervisado

El aprendizaje supervisado estima una función *f* que relaciona variables de entrada *X* con un objetivo *y* a
partir de ejemplos etiquetados. Hay dos tipos de problema:

- **Clasificación**, cuando *y* es una categoría. Aquí: ¿gana el local?
- **Regresión**, cuando *y* es numérica. Aquí: margen, total de puntos, y puntos, rebotes y asistencias de un
  jugador.

El objetivo no es memorizar los datos de entrenamiento, sino **generalizar** a datos nuevos. Por eso el
desempeño se mide en datos que el modelo nunca vio.

## 5.2 Algoritmos utilizados

- **Regresión logística.** Modela la probabilidad como P(y=1 | x) = 1 / (1 + e^-(β·x)). Es lineal en el logit,
  fácil de interpretar y suele estar bien calibrada. Se usa con regularización L2 (C = 0.3) y variables
  estandarizadas.
- **Regresión Ridge.** Es la regresión lineal por mínimos cuadrados con penalización L2 (α·‖β‖²). Reduce la
  varianza cuando las variables están correlacionadas, como ocurre aquí entre promedios de 5 y de 10 partidos.
- **Random Forest.** Promedia muchos árboles de decisión entrenados sobre muestras *bootstrap* y subconjuntos de
  variables (*bagging*). Captura relaciones no lineales y reduce la varianza de un árbol individual.
- ***Gradient Boosting*** (clásico e *Histogram-based*). Construye árboles en secuencia, de modo que cada árbol
  corrige el error del anterior siguiendo el gradiente de la función de pérdida. La versión basada en
  histogramas (`HistGradientBoosting`) discretiza las variables, es rápida con cientos de miles de filas y
  maneja valores faltantes de forma nativa.

## 5.3 Validación y fuga de información (*data leakage*)

En series temporales, la validación cruzada aleatoria es optimista, porque deja usar el futuro para predecir el
pasado. Se usa una **partición temporal por temporadas**: el modelo se ajusta con temporadas antiguas, se elige
con una intermedia y se evalúa con las más recientes.

La **fuga de información** ocurre cuando una variable contiene datos que no estarían disponibles al momento de
predecir; por ejemplo, incluir el propio partido en un promedio. Se evita calculando toda variable con
`shift(1)` antes de cualquier promedio y ajustando el escalado solo con los datos de entrenamiento, dentro de un
*pipeline*.

## 5.4 Métricas de evaluación

- **Clasificación.**
  - *Accuracy*: proporción de aciertos.
  - Precisión, *recall* y F1: equilibrio entre falsos positivos y falsos negativos.
  - **ROC-AUC**: capacidad de ordenar los casos. 0.5 equivale al azar.
  - **Brier**: media de (p − y)². Evalúa la probabilidad completa, no solo el acierto; menor es mejor.
  - **Log loss**: penaliza mucho las predicciones seguras que resultan erróneas.
- **Regresión.**
  - **MAE**: error absoluto medio, en las unidades del objetivo.
  - **RMSE**: penaliza más los errores grandes.
  - **R²**: proporción de la varianza explicada.
- **Referencias ingenuas.** Un modelo solo aporta valor si mejora métodos triviales: "siempre gana el local",
  "el margen promedio" o "el promedio de los últimos 10 partidos del jugador".

## 5.5 Calibración de probabilidades

Una probabilidad está **calibrada** si, de todos los casos a los que se asignó 70%, aproximadamente el 70%
ocurre. El **escalado de Platt** ajusta una regresión logística sobre la salida del modelo, usando datos de
validación, para corregir la calibración.

El **ECE** (*Expected Calibration Error*) promedia, por tramos, la diferencia entre la probabilidad predicha y
la frecuencia observada.

## 5.6 Distribuciones predictivas para conteos

Puntos, rebotes y asistencias son **conteos** (enteros no negativos) con más varianza que una Poisson, lo que
se conoce como sobredispersión. La **Binomial Negativa** con media μ y dispersión α tiene varianza μ + αμ².

En este proyecto:

- α se estima por máxima verosimilitud **por nivel de la media proyectada**, porque los jugadores de pocos
  puntos tienen una dispersión relativa mayor.
- Se aplica una **recalibración G del PIT**: una transformación monótona de la función de distribución que
  corrige la forma sin cambiar la media.

El **PIT** (*Probability Integral Transform*) aplica la función de distribución predicha al valor observado. Si
la distribución es correcta, el PIT es uniforme, y el intervalo del 10% al 90% debe contener el 80% de los casos.
Esa es la **cobertura PIT**. Con conteos se usa el PIT aleatorizado.

## 5.7 Simulación Monte Carlo y cópula gaussiana

PRA = PTS + REB + AST es una suma de variables **correlacionadas**: un partido con más minutos sube las tres. Una
**cópula gaussiana** genera normales correlacionadas, las convierte en uniformes y les aplica la inversa de cada
distribución marginal.

Así se simulan miles de partidos con las correlaciones observadas. La distribución de PRA y la probabilidad de
superar una línea salen de esas simulaciones.

## 5.8 Proceso ETL y Data Warehouse

**ETL** (*Extract, Transform, Load*) consiste en extraer datos de las fuentes, transformarlos (limpieza,
validación, variables) y cargarlos en un almacén preparado para el análisis.

El **Data Warehouse** organiza los datos en tablas de **hechos** y de **dimensiones**:

- hechos: estadísticas por partido y predicciones;
- dimensiones: equipos, jugadores, partidos y modelos.

Con esa estructura se consultan y se auditan los resultados.

## 5.9 MLOps y arquitectura web

**MLOps** aplica prácticas de ingeniería de software al ciclo de vida de los modelos: reproducibilidad,
automatización, registro de versiones y métricas, despliegue y monitoreo. La plataforma sigue una arquitectura
cliente-servidor:

- una **API REST** (FastAPI) que expone datos y predicciones en JSON y valida las entradas con **Pydantic**;
- un **dashboard** (Streamlit) que consume la API;
- un **proxy inverso** (Nginx) que publica ambos servicios en el puerto 80;
- **systemd**, que mantiene los servicios activos.

## 5.10 CRISP-DM

*Cross-Industry Standard Process for Data Mining* es una metodología de seis fases iterativas: comprensión del
negocio, comprensión de los datos, preparación, modelado, evaluación y despliegue (ver el documento 6).
