# 17. Conclusiones y trabajos futuros

## Conclusiones

1. **Sí fue posible construir la plataforma** con datos públicos, software libre y una sola instancia EC2 más
   S3. Incluye ETL, modelos, base de datos, API, dashboard y despliegue. El costo es de unos 0.10 USD por hora
   de uso, muy por debajo del presupuesto de 40 USD.
2. **Los modelos superan a las referencias ingenuas en temporadas nunca vistas**, con mejoras realistas:
   - **Partidos:** accuracy de 0.679 frente a 0.549 de "siempre local"; Brier de 0.2086 frente a 0.2481;
     ROC-AUC de 0.730.
   - **Jugadores:** R² de 0.49 (PTS) y 0.55 (PRA); RMSE de PTS 6.19 frente a 6.37 del promedio de los últimos
     10.

   La mejora en jugadores es modesta. El promedio reciente ya es un buen predictor, y lo que agrega el proyecto
   está sobre todo en la **cuantificación de la incertidumbre**.
3. **Las probabilidades están calibradas.**
   - El nivel de confianza "alta" acertó el 79% y el "media" el 60%, en línea con sus probabilidades.
   - En jugadores, la cobertura PIT del intervalo del 80% quedó entre 0.79 y 0.81, con un Brier menor que el
     de la climatología en las cuatro estadísticas.
4. **El rigor metodológico fue decisivo.**
   - La partición temporal y las pruebas contra fuga de datos evitaron métricas infladas.
   - Evaluar por subgrupos reveló problemas que el promedio global ocultaba: los intervalos demasiado estrechos
     en jugadores de pocos puntos y el sesgo de P(superar). Se corrigieron con la dispersión por nivel y la
     recalibración G.
5. **Hay límites que los datos públicos no pueden resolver.** Las lesiones y las bajas de último minuto son la
   principal fuente de error en jugadores, y el total de puntos de un partido es poco predecible (R² 0.097). Se
   documentan en lugar de ocultarse.
6. **La arquitectura respondió a una restricción real.** La NBA API bloquea las IPs de nube, así que el
   patrón *snapshot* separa el trabajo: el PC procesa y la EC2 sirve. La plataforma queda reproducible y barata,
   y lo mismo se puede aplicar a otras fuentes con restricciones similares.

## Trabajos futuros

| Línea | Descripción |
|---|---|
| Disponibilidad de jugadores | Integrar un reporte de lesiones confiable (oficial o comunitario) para excluir bajas confirmadas. Es la mejora con mayor impacto esperado |
| Recalibración específica de PRA | Una G propia para PRA, para corregir la tendencia por nivel (cobertura por quintil de 0.71 a 0.85) |
| Variables de ritmo y alineaciones | Posesiones estimadas, minutos proyectados y efecto de compañeros ausentes |
| Modelos para *playoffs* | Entrenamiento o ajuste específico (más defensa y rotaciones cortas) |
| Evaluación live acumulada | Con la temporada avanzada, contrastar las métricas live con las de test y detectar deriva |
| Suavizado de la distribución | Eliminar los pequeños escalones que la recalibración G deja en algunas probabilidades puntuales |
| Automatización en la nube | Si apareciera una fuente de datos accesible desde AWS, programar la rutina diaria en la propia instancia |
| Accesibilidad | Pruebas con lectores de pantalla y un modo de alto contraste |
| Interpretabilidad | Explicar cada predicción (contribución de las variables) para fines didácticos |
