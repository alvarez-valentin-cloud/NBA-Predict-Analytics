# 4. Alcance y limitaciones

## Alcance

- **Datos.** Temporadas 2015-16 a 2026-27 (en curso), en temporada regular y *playoffs*, tanto por equipo
  como por jugador. El calendario oficial se usa para los partidos futuros y para identificar al local
  designado en sedes neutrales.
- **Predicciones de partido.** Probabilidad de victoria local y visitante, margen, total de puntos, marcador
  estimado y nivel de confianza con su acierto histórico.
- **Predicciones de jugador.** Proyección de PTS, REB, AST y PRA, el rango probable (percentiles 10 a 90) y la
  probabilidad de superar o quedar por debajo de cualquier línea.
- **Plataforma.** Base de datos, API REST, dashboard web y despliegue en una instancia EC2. Las predicciones
  se actualizan con una rutina diaria.
- **Uso.** Exclusivamente educativo y demostrativo.

## Limitaciones

| Limitación | Consecuencia | Mitigación |
|---|---|---|
| **No se modelan lesiones, descansos ni bajas de último minuto**: no existe una fuente gratuita y confiable | Se pueden publicar proyecciones de jugadores que no juegan. En una prueba con datos reales (27-nov-2026), 47 de los incluidos no jugaron | La plantilla probable se basa en los partidos recientes; se advierte en la interfaz y en `meta.json`; la evaluación *live* mide la tasa de "predicho pero no jugó" |
| La NBA API (`stats.nba.com`) bloquea las IPs de nube (AWS) | La extracción y el entrenamiento no pueden correr en la EC2 | Se hacen en el PC y la EC2 solo sirve lo que baja de S3 (patrón *snapshot*) |
| El total de puntos es poco predecible (R² 0.097 en test) | El marcador exacto tiene mucha incertidumbre | Se informa; la interfaz muestra el marcador como estimación |
| Mejora modesta sobre los promedios recientes en jugadores (RMSE de PTS 6.19 frente a 6.37) | El valor está sobre todo en las probabilidades calibradas, más que en la proyección puntual | Se informa sin exagerar |
| Las probabilidades de varias selecciones están correlacionadas | Multiplicarlas da un resultado incorrecto | La interfaz y la API lo advierten; no hay combinadas |
| PRA conserva un sesgo leve por nivel (cobertura de 0.71 a 0.85 por quintil) | En jugadores de PRA muy bajo o muy alto el intervalo es algo estrecho o amplio | Documentado; una recalibración propia para PRA queda como trabajo futuro |
| Modelos entrenados solo con temporada regular | No se recomiendan para *playoffs* | Solo se predicen partidos de temporada regular |
| Jugadores con menos de 5 partidos previos o menos de 10 minutos de promedio | Fuera del dominio del modelo | La API responde 422 con el motivo |
| AWS Academy: sesiones de 4 h, credenciales temporales y presupuesto de 40 USD | La instancia no está siempre encendida y la IP pública cambia | Se enciende solo para presentar; ver `docs/DESPLIEGUE_EC2.md` |
| Datos sujetos a los términos de uso de NBA.com | No se redistribuyen | `data/` y `models/saved/` no se versionan en Git |
