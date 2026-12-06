# 1. Planteamiento del problema

Las estadísticas de la NBA son públicas y abundantes, pero en bruto no responden preguntas útiles. Por ejemplo:
¿qué tan probable es que gane el equipo local esta noche? ¿Cuántos puntos se espera que anote un jugador? ¿Qué
probabilidad hay de que supere cierta cifra? Responder exige integrar miles de registros, construir variables
sin usar información del futuro y expresar el resultado con su incertidumbre.

En la práctica, las herramientas al alcance de estudiantes y aficionados presentan tres problemas:

1. **Promedios simples presentados como pronósticos.** "Promedia 25 puntos" no dice qué tan probable es anotar
   más de 24.5. Tampoco ajusta por rival, descanso, localía o tendencia reciente.
2. **Ausencia de validación.** Rara vez se informa qué tan bien funcionó el método en temporadas que no se usaron
   para construirlo, ni se compara con una referencia sencilla (por ejemplo, "siempre gana el local").
3. **Probabilidades sin respaldo.** Se muestran porcentajes que no provienen de una distribución estadística y
   que no se comprueban contra lo que realmente ocurrió (calibración).

En el contexto académico de México hay además una barrera de acceso. Los proyectos de ciencia de datos aplicados
a un tema cercano a los estudiantes, como el deporte, suelen depender de servicios de pago o de infraestructura
costosa.

**Pregunta de investigación.** ¿Es posible construir, con datos públicos, herramientas de código abierto y un
presupuesto de nube menor a 40 USD, una plataforma web que prediga resultados de partidos y estadísticas
individuales de la NBA? Las predicciones tendrían que publicarse con probabilidades calibradas, validarse en
temporadas nunca vistas y presentarse de forma comprensible y honesta sobre su incertidumbre.
