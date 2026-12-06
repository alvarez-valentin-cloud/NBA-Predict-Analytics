# 2. Justificación del proyecto

## Relevancia

- **Formativa.** El proyecto recorre el ciclo completo de un sistema de Machine Learning en producción:
  extracción, limpieza, ingeniería de variables sin fuga de información, comparación de algoritmos,
  calibración, base de datos, API, interfaz web y despliegue en la nube. Es un caso de estudio reproducible
  para cursos de ciencia de datos.
- **Rigor.** Muestra cómo evaluar un modelo correctamente: partición temporal, referencias ingenuas, métricas
  de probabilidad (Brier, calibración, cobertura de intervalos) y seguimiento de las predicciones contra los
  resultados reales (evaluación *live*).
- **Bajo costo.** Usa datos públicos (`nba_api`), software libre (Python, scikit-learn, FastAPI, Streamlit,
  PostgreSQL) y una sola instancia EC2 con S3. El costo estimado es de unos 0.10 USD por hora de presentación.

## Criterios SEAES

**Criterio principal: Vanguardia.** Se incorpora el aprendizaje automático como tecnología emergente para
transformar datos deportivos históricos en información comprensible:

- modelos supervisados comparados entre sí (regresión logística, Ridge, Random Forest y *gradient boosting*);
- distribuciones predictivas (Binomial Negativa con dispersión por nivel) y simulación Monte Carlo con cópula
  gaussiana para la suma PTS+REB+AST;
- prácticas de MLOps reproducibles: rutina diaria automatizada, registro de modelos y métricas en base de datos,
  recarga en caliente de modelos en la API y despliegue con systemd y Nginx;
- visualización interactiva (Plotly) con alternativas accesibles.

**Criterio complementario: Excelencia.** El rigor científico se demuestra con:

- validación temporal estricta: train 2015-16 a 2022-23, validación 2023-24 y test 2024-25 y 2025-26, sin
  mezclar temporadas;
- pruebas automáticas que verifican la ausencia de fuga de datos (59 pruebas con `pytest`);
- comparación con referencias ingenuas y publicación de las métricas buenas y de las débiles (por ejemplo, el
  R² de 0.097 del total de puntos);
- documentación completa y reproducibilidad: versiones fijadas en `requirements.txt` y la misma versión de
  scikit-learn en el PC y en la EC2.

## Ámbito nacional

El proyecto se plantea como analítica deportiva accesible para estudiantes y comunidades educativas de México,
en particular de Puebla. Usa un tema cercano (el baloncesto profesional) para acercar a los estudiantes a la
ciencia de datos y al Machine Learning con herramientas de bajo costo. La interfaz y la documentación están en
español, y las horas de los partidos se muestran en hora del centro de México (CDMX).

## Accesibilidad, transparencia y protección de datos

- **Accesibilidad.** Todo gráfico tiene una tabla alternativa ("Ver tabla") y texto descriptivo. La
  información no depende solo del color: hay leyendas y etiquetas. El tema oscuro tiene contraste revisado.
- **Transparencia.** Cada vista con predicciones muestra la fecha de generación, la temporada, la fecha de los
  datos y una advertencia de incertidumbre. Los niveles de confianza van acompañados de su acierto histórico
  (por ejemplo, "confianza alta: 79% de acierto en test").
- **Protección de datos.** Solo se usan estadísticas deportivas públicas; no hay datos personales sensibles.
  Las credenciales nunca se versionan: `.env` y las llaves de AWS están fuera del repositorio, y la EC2 usa
  el rol de la instancia, sin llaves.
- **Ética.** El uso es educativo: no hay dinero, apuestas reales ni enlaces a casas de apuestas, y no se
  muestran logos oficiales, solo las abreviaturas de los equipos.
