# PROMPT MAESTRO: NBA PREDICT ANALYTICS

## 1. Rol y objetivo

Actúa como un arquitecto de software senior, científico de datos, ingeniero especializado en Machine Learning y experto en despliegues AWS.

Quiero desarrollar un proyecto académico llamado **NBA Predict Analytics**, una plataforma inteligente que utilice datos históricos y estadísticas de la NBA para predecir resultados de partidos y estimar el rendimiento individual de los jugadores.

El proyecto debe desarrollarse principalmente en Python, tener una arquitectura modular, contar con una interfaz web interactiva y desplegarse en AWS EC2.

El desarrollo debe ser real, funcional, reproducible y documentado. No quiero únicamente ejemplos ficticios ni código de demostración: necesito implementar un sistema que pueda entrenar modelos con datos reales, generar predicciones y evaluar su precisión.

## 2. Funcionalidades principales

### A. Predicción de partidos NBA

El sistema debe analizar los próximos encuentros y proporcionar:

- Probabilidad de victoria del equipo local.
- Probabilidad de victoria del equipo visitante.
- Marcador estimado de ambos equipos.
- Diferencia de puntos proyectada.
- Análisis estadístico de los dos equipos.
- Nivel de confianza de las predicciones.

Las probabilidades de victoria de ambos equipos deben sumar aproximadamente 100%.

### B. Predicción individual de jugadores

El sistema debe permitir consultar a los jugadores que participarán en un encuentro y generar proyecciones individuales de:

1. Puntos (Points).
2. Rebotes (Rebounds).
3. Asistencias (Assists).
4. PRA (Points + Rebounds + Assists).

Para cada jugador se debe mostrar:

- Promedio de los últimos 5 partidos.
- Promedio de los últimos 10 partidos.
- Promedio de la temporada.
- Rendimiento contra el equipo rival.
- Minutos promedio por partido.
- Estadísticas como local y visitante.
- Proyección de puntos, rebotes y asistencias.
- Proyección total de PRA.

### C. Probabilidades estadísticas

El sistema debe calcular la probabilidad de que un jugador alcance diferentes cantidades estadísticas.

Ejemplo:

| Mercado estadístico | Línea | Probabilidad de superar |
|---|---:|---:|
| Puntos | 25.5 | 72% |
| Rebotes | 7.5 | 64% |
| Asistencias | 5.5 | 59% |
| PRA | 38.5 | 68% |

Las probabilidades deben calcularse mediante distribuciones predictivas o simulaciones estadísticas respaldadas por el modelo, no mediante porcentajes inventados.

Permitir que el usuario introduzca una línea personalizada y consultar la probabilidad de superar o no alcanzar ese valor.

Distinguir entre superar una línea, quedar por debajo y obtener exactamente el valor de la línea cuando corresponda.

## 3. Obtención y preparación de datos

Utilizar fuentes de datos reales de la NBA, priorizando fuentes abiertas y APIs con condiciones de uso compatibles con el proyecto.

Investigar alternativas como:

- NBA API y sus estadísticas disponibles.
- Kaggle para conjuntos de datos históricos.
- Otras fuentes deportivas abiertas y documentadas.

Implementar un proceso ETL en Python que permita:

1. Extraer estadísticas históricas.
2. Obtener información de equipos y jugadores.
3. Limpiar datos faltantes.
4. Eliminar registros duplicados.
5. Identificar valores atípicos.
6. Normalizar y transformar variables.
7. Generar características predictivas.
8. Separar datos de entrenamiento, validación y prueba respetando el orden temporal.
9. Guardar datasets originales y procesados.

No utilizar información futura para entrenar predicciones de partidos pasados. Evitar data leakage.

## 4. Variables para Machine Learning

Considerar las siguientes variables:

- Estadísticas de los últimos 5 y 10 partidos.
- Promedios de temporada.
- Minutos jugados.
- Efectividad de tiro.
- Porcentaje de triples.
- Rebotes ofensivos y defensivos.
- Asistencias.
- Pérdidas de balón.
- Rendimiento del equipo.
- Fortaleza defensiva del rival.
- Ventaja de localía.
- Días de descanso.
- Partidos consecutivos (back-to-back).
- Historial de enfrentamientos.
- Disponibilidad del jugador, cuando existan datos fiables.

Documentar qué variables se utilizan para cada modelo y justificar su importancia.

## 5. Modelos de Machine Learning

Implementar aprendizaje supervisado utilizando Python y Scikit-learn.

Evaluar diferentes algoritmos:

**Para predicción de resultados:**
- Logistic Regression.
- Random Forest Classifier.
- Gradient Boosting.

**Para predicción de estadísticas individuales:**
- Random Forest Regressor.
- Gradient Boosting Regressor.
- HistGradientBoostingRegressor.

Seleccionar los modelos que presenten mejores resultados en validación temporal.

Implementar modelos independientes o una arquitectura multiobjetivo para estimar puntos, rebotes y asistencias.

Para calcular probabilidades estadísticas, utilizar distribuciones predictivas calibradas, simulaciones Monte Carlo o métodos equivalentes que tengan sustento matemático.

Evaluar las predicciones con:

- MAE.
- RMSE.
- R².
- Accuracy.
- Precision.
- Recall.
- F1-score.
- ROC-AUC cuando corresponda.
- Brier Score para probabilidades.

Implementar validación cruzada temporal y optimización de hiperparámetros cuando los recursos lo permitan.

## 6. Data Warehouse y almacenamiento

Utilizar AWS S3 como Data Warehouse económico.

Organizar los datos de la siguiente manera:

- /raw: datos originales.
- /processed: datos limpios.
- /features: variables predictivas.
- /models: modelos entrenados.
- /predictions: predicciones generadas.

Implementar la comunicación con S3 mediante Boto3.

Utilizar PostgreSQL y SQLAlchemy para almacenar:

- Equipos.
- Jugadores.
- Partidos.
- Estadísticas.
- Historial de predicciones.
- Resultados de evaluaciones.
- Metadatos de los modelos.

Evitar almacenar repetidamente información innecesaria.

## 7. Backend con FastAPI

Desarrollar una API REST utilizando FastAPI y Pydantic.

Crear endpoints como:

- GET /games: consultar próximos partidos.
- GET /teams: consultar equipos.
- GET /players: consultar jugadores.
- GET /players/{id}/stats: consultar estadísticas.
- POST /predict/game: predecir resultado de un partido.
- POST /predict/player: generar proyección individual.
- POST /predict/pra: calcular proyección de PRA.
- POST /predict/probability: calcular probabilidades de superar una línea.
- GET /predictions/history: consultar predicciones anteriores.
- GET /model/metrics: consultar métricas de los modelos.

La API debe cargar los modelos entrenados desde archivos serializados, manejar errores y documentarse mediante Swagger/OpenAPI.

## 8. Frontend con Streamlit

Crear un dashboard moderno, profesional, intuitivo y responsive.

La interfaz debe contener las siguientes secciones:

**Dashboard principal**
- Próximos partidos.
- Equipos participantes.
- Probabilidades de victoria.
- Resultados proyectados.
- Resumen de predicciones.

**Análisis de partidos**
- Selección de encuentro.
- Comparación de estadísticas.
- Probabilidades de victoria.
- Marcador proyectado.
- Gráficas comparativas.

**Análisis de jugadores**
- Buscador de jugadores.
- Selección de partido.
- Puntos, rebotes y asistencias proyectados.
- PRA proyectado.
- Comparación entre últimos 5, últimos 10 y temporada.

**Calculadora de probabilidades**
- Selección de jugador.
- Selección de estadística.
- Introducción de una línea personalizada.
- Probabilidad de superar la línea.
- Probabilidad de quedar por debajo.
- Distribución visual de resultados posibles.

**Evaluación del modelo**
- MAE, RMSE y R².
- Accuracy y F1 cuando corresponda.
- Gráficas de predicciones frente a valores reales.
- Evolución del rendimiento del modelo.

Todas las predicciones deben mostrar la fecha de generación, la temporada analizada y una advertencia sobre su incertidumbre.

## 9. Arquitectura tecnológica

Utilizar obligatoriamente:

- Python 3.10 o superior.
- Pandas.
- NumPy.
- Scikit-learn.
- FastAPI.
- Uvicorn.
- Streamlit.
- PostgreSQL.
- SQLAlchemy.
- Pydantic.
- Boto3.
- Joblib.
- Plotly.
- Git y GitHub.

Arquitectura:

1. Módulo de extracción de datos.
2. Módulo ETL.
3. Data Warehouse en AWS S3.
4. Base de datos PostgreSQL.
5. Módulo de entrenamiento ML.
6. Módulo de inferencia.
7. Backend FastAPI.
8. Dashboard Streamlit.
9. Infraestructura AWS EC2.

## 10. Despliegue en AWS: presupuesto máximo de 40 USD

Este requisito es prioritario.

El proyecto se desarrollará utilizando una cuenta académica de AWS con un presupuesto disponible de 40 USD en créditos gratuitos.

Diseñar una arquitectura económica que incluya:

- Una sola instancia EC2 para ejecutar FastAPI, Streamlit y PostgreSQL.
- AWS S3 para almacenamiento de datasets y modelos.
- Ubuntu Server.
- Nginx como proxy inverso, si los recursos lo permiten.
- Systemd para administrar los servicios.
- Variables de entorno para credenciales y configuraciones.
- Security Groups configurados correctamente.
- Acceso mediante SSH.

No utilizar servicios costosos o innecesarios como RDS, SageMaker, Redshift, EKS o servicios administrados de alto consumo.

Priorizar instancias elegibles para los beneficios académicos disponibles y verificar sus condiciones antes de desplegar.

Implementar controles de presupuesto:

- Consultar el saldo disponible.
- Revisar costos estimados antes de crear recursos.
- Configurar alertas de facturación.
- Evitar instancias encendidas cuando no sean necesarias.
- Evitar almacenamiento y tráfico innecesarios.
- Documentar cómo detener y eliminar los recursos al finalizar.

El presupuesto de 40 USD es un límite, no una garantía de que todos los recursos sean gratuitos. Verificar la elegibilidad y los precios vigentes en la cuenta antes de cada implementación.

## 11. Tecnología emergente y criterio SEAES

Integrar Machine Learning como tecnología emergente, complementándolo con simulaciones predictivas y procesos reproducibles de MLOps.

Criterios SEAES propuestos:

**Criterio principal: Vanguardia.**

Justificar la incorporación de modelos de aprendizaje automático, análisis predictivo y visualización avanzada para transformar datos deportivos históricos en información comprensible.

**Criterio complementario: Excelencia.**

Demostrar rigor científico mediante validación temporal, comparación de algoritmos, métricas de desempeño, documentación y reproducibilidad.

Justificar el ámbito nacional como un proyecto de analítica deportiva accesible para estudiantes y comunidades educativas de México, particularmente Puebla, fomentando el aprendizaje de ciencia de datos y Machine Learning con herramientas de bajo costo.

Incluir accesibilidad, transparencia, protección de datos y explicación de las limitaciones de los modelos.

## 12. Estructura del proyecto

Organizar el repositorio de GitHub de manera modular:

NBA-Predict-Analytics/
│
├── backend/
│   ├── main.py
│   ├── routes/
│   ├── schemas/
│   ├── services/
│   └── database/
│
├── frontend/
│   └── dashboard.py
│
├── data/
│   ├── raw/
│   ├── processed/
│   └── features/
│
├── etl/
│   ├── extract.py
│   ├── transform.py
│   └── load.py
│
├── models/
│   ├── training/
│   ├── evaluation/
│   └── saved/
│
├── storage/
│   └── s3_client.py
│
├── config/
├── tests/
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
└── architecture.md

## 13. Documentación y entregables académicos

Generar:

1. Planteamiento del problema.
2. Justificación del proyecto.
3. Objetivo general y objetivos específicos.
4. Alcance y limitaciones.
5. Marco teórico.
6. Metodología CRISP-DM.
7. Diccionario de datos.
8. Diagrama de arquitectura.
9. Proceso ETL.
10. Justificación de algoritmos.
11. Evaluación de modelos.
12. Evidencia de funcionamiento.
13. Manual de instalación.
14. Manual de usuario.
15. Documentación de API.
16. Evidencia del despliegue AWS.
17. Conclusiones y trabajos futuros.

## 14. Forma de trabajo

Desarrolla el proyecto por fases, sin intentar construir todo de una sola vez.

FASE 1: Análisis de requisitos y diseño de arquitectura.

FASE 2: Investigación y obtención de datos históricos.

FASE 3: Preparación de datos y construcción del ETL.

FASE 4: Entrenamiento y evaluación de modelos ML.

FASE 5: Desarrollo de PostgreSQL y SQLAlchemy.

FASE 6: Desarrollo de la API FastAPI.

FASE 7: Desarrollo del dashboard Streamlit.

FASE 8: Integración y pruebas.

FASE 9: Despliegue en AWS EC2 y conexión con S3.

FASE 10: Documentación y presentación académica.

Para cada fase:

- Explica qué se va a desarrollar.
- Indica qué archivos se deben crear.
- Proporciona el código completo.
- Explica dónde colocar cada archivo.
- Proporciona los comandos necesarios para Windows y Ubuntu cuando corresponda.
- Indica cómo ejecutar y probar cada componente.
- Identifica errores comunes y cómo solucionarlos.
- No avances a la siguiente fase hasta verificar que la actual funciona.

## 15. Reglas importantes

- No inventar estadísticas ni resultados de partidos.
- No presentar predicciones como certezas.
- No utilizar datos futuros para entrenar modelos históricos.
- No generar porcentajes sin respaldo estadístico.
- No utilizar APIs de pago sin autorización.
- No exceder el presupuesto de AWS.
- No exponer credenciales, claves privadas ni archivos .env.
- No utilizar arquitecturas innecesariamente complejas.
- Mantener el proyecto completamente reproducible.
- Priorizar el funcionamiento real sobre el diseño visual.

**RESULTADO FINAL ESPERADO:**

Una plataforma web funcional llamada NBA Predict Analytics, desplegada en AWS EC2, capaz de consultar partidos de la NBA, analizar equipos y jugadores, predecir resultados, estimar puntos, rebotes, asistencias y PRA, y calcular probabilidades estadísticas individuales utilizando modelos de Machine Learning entrenados con datos históricos reales.

Comienza por la FASE 1: presenta la arquitectura propuesta, las fuentes de datos, los costos estimados y las decisiones técnicas. No escribas todo el código todavía.