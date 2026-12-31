# Roadmap

Cada fase es un corte vertical que funciona de punta a punta. No se empieza una fase con la anterior a medias.

## Fase 0: esqueleto andante
* [x] Normas de git: fin de línea, formato del editor y exclusión de secretos
* [x] Validación de mensajes de commit y de nombres de rama: hooks locales y CI con los mismos scripts
* [x] CI: commits, rama, escaneo de secretos con gitleaks, Dependabot
* [x] Decisiones iniciales registradas en ADR
* [x] API con chequeos de salud (liveness y readiness contra la base)
* [x] PostgreSQL con pgvector en Docker Compose
* [x] CI del backend: ruff, mypy, import-linter, pytest con cobertura y contrato OpenAPI
* [x] Chequeo de salud de Ollama en readiness
* [x] Publicar el repositorio y proteger `main`: PR obligatorio, CI en verde, historial lineal

## Fase 1: ingesta de la normativa
* [x] Elegir el corpus inicial: las resoluciones generales de facturación electrónica más consultadas (ADR-0006)
* [x] Confirmar las condiciones de reutilización de los textos de la fuente oficial (ADR-0006)
* [x] Descarga reproducible con la URL oficial y la fecha de cada norma
* [x] División en fragmentos que respeta la estructura (artículo, inciso), con tests
* [x] Modelo de datos: norma, fragmento, vector y modelo con que se calculó (migraciones con Alembic, ADR-0007)
* [x] Comando de ingesta que descarga, divide y guarda, sin duplicar lo que no cambió

## Fase 2: búsqueda y evaluación de la recuperación (ADR-0005)
* [x] Puerto `EmbeddingModel` y adaptador de Ollama; elegir el modelo midiendo (ADR-0008)
* [x] Búsqueda híbrida: vectores más palabras, con filtro por vigencia
* [x] Set de evaluación versionado: preguntas con la norma y el artículo que las responden, y preguntas sin respuesta en el corpus
* [x] Evaluación de la recuperación en la CI con vectores precalculados y un mínimo que corta

## Fase 3: respuestas con citas
* [x] Puerto `LanguageModel` y adaptador de Ollama; elegir el modelo midiendo (ADR-0011)
* [x] Respuesta con citas verificadas en código; "no encontré" cuando no hay fragmento relevante (ADR-0012)
* [x] Evaluación de fidelidad de punta a punta, en local, con el resultado registrado ([docs/evaluacion-de-respuestas.md](evaluacion-de-respuestas.md))
* [x] Modelo de amenazas de la IA en un ADR (OWASP Top 10 para LLM: inyección de prompt, salida no validada; ADR-0010)
* [x] Preguntas trampa en el set de evaluación: intentos de inyección y preguntas fuera de tema
* [x] Tests con un fragmento de norma que esconde una orden, para comprobar que no cambia la respuesta
* [x] Endpoint de consultas con límites de tamaño y de frecuencia

## Fase 4: servidor MCP
* [x] Exponer la búsqueda de normativa como herramienta MCP, para usarla desde cualquier cliente compatible

## Fase 5: interfaz y observabilidad
* [x] Interfaz web mínima para preguntar y ver las citas
* [x] Trazas con OpenTelemetry de cada consulta: búsqueda, modelo, tiempos (sin el texto de la pregunta)

## Fase 6: relevancia
* [x] Medir un reordenador de fragmentos contra el parecido de vectores: no se suma por ahora (ADR-0018)
* [x] Buscar con la pregunta sin saludos ni datos de quien pregunta (ADR-0019)
* [x] Glosario de sinónimos fiscales en la búsqueda por palabras, medido con preguntas de vocabulario (ADR-0020)
* [x] Medir el umbral de "no encontré" con el glosario: queda como está (ADR-0021)
* [x] Medir cómo hacer que la búsqueda entienda el vocabulario de la calle: queda como está (ADR-0022)

## Plan de sprints

Sprints de 2 semanas, de lunes a viernes de la semana siguiente. Las fechas son la referencia: si un sprint se corre, se corren los que siguen, y lo que no entra vuelve al siguiente en vez de estirar el sprint.

### Cómo se trabaja
* **Al empezar:** las tareas del sprint pasan a Issues, asignadas al milestone del sprint (cada sprint es un milestone con su fecha de cierre).
* **Al cerrar:** se marcan las tareas hechas en las fases de arriba y se anota en una línea qué salió, qué no y por qué.
* **Terminado, para cualquier tarea:** CI en verde, tests de lo nuevo, ADR si hubo una decisión y este roadmap al día.

| Sprint | Fechas | Objetivo |
|---|---|---|
| 1 | 4 al 15 de enero de 2027 | Cerrar la fase 0 y tener las primeras normas descargadas |
| 2 | 18 al 29 de enero | Normas guardadas en la base, partidas en artículos e incisos |
| 3 | 1 al 12 de febrero | Elegir el modelo de vectores con un set de evaluación propio |
| 4 | 15 al 26 de febrero | Búsqueda híbrida medida en la CI |
| 5 | 1 al 12 de marzo | Responder con citas verificadas o decir "no encontré" |
| 6 | 15 al 26 de marzo | Abrir las consultas: endpoint con límites y servidor MCP |
| 7 | 29 de marzo al 9 de abril | Interfaz web y trazas: Inciso completo |
| 8 | 12 al 23 de abril | Reordenar los fragmentos para separar mejor lo que responde de lo que no |
| 9 | 26 de abril al 7 de mayo | Glosario: que la búsqueda entienda el vocabulario de la calle |
| 10 | 10 al 21 de mayo | Umbral con el glosario: que las preguntas de vocabulario lleguen al modelo |
| 11 | 24 de mayo al 4 de junio | Vocabulario en la búsqueda: el artículo correcto aunque la pregunta use palabras de la calle |

### Sprint 1: cierre de la fase 0 y descarga
* Chequeo de salud de Ollama en readiness
* Publicar el repositorio, proteger `main` y armar el tablero
* Elegir el corpus inicial y confirmar las condiciones de reutilización
* Descarga reproducible con la URL oficial y la fecha de cada norma

**Terminado cuando:** `main` acepta cambios solo por PR con CI en verde y un comando descarga el corpus inicial igual cada vez.

**Cierre (2026-12-25):** salió todo salvo el tablero de GitHub Projects, que espera el permiso `project` de `gh` (issue #1); los sprints se siguen como milestones.

### Sprint 2: normas en la base
* Modelo de datos con Alembic: norma, fragmento, vector y modelo con que se calculó
* División en fragmentos por artículo e inciso, con tests sobre normas reales
* Comando de ingesta que descarga, divide y guarda

**Terminado cuando:** la ingesta deja el corpus en la base y correrla dos veces no duplica nada.

**Cierre (2026-12-26):** salió completo. 4 normas y 287 fragmentos; la segunda ingesta da "sin cambios" y conserva los vectores. Una norma ya guardada solo se reescribe si cambian sus fragmentos.

### Sprint 3: modelo de vectores
* Set de evaluación versionado: preguntas con la norma y el artículo que las responden, y preguntas sin respuesta
* Puerto `EmbeddingModel` y adaptador de Ollama
* Comparar al menos dos modelos con el set y registrar la elección en un ADR

**Terminado cuando:** hay un ADR con la elección del modelo y los números que la justifican.

**Cierre (2026-12-26):** salió completo. Se compararon bge-m3, embeddinggemma y qwen3-embedding:0.6b con 43 preguntas; quedó qwen3 por la separación entre preguntas con y sin respuesta (ADR-0008). Los tres fallan en las mismas preguntas, por vocabulario ("monotributista" contra "Régimen Simplificado") y por dos artículos modificatorios que se parecen a todo: queda para la búsqueda híbrida del sprint 4.

### Sprint 4: búsqueda
* Búsqueda híbrida (vectores más palabras) con filtro por vigencia
* Vectores precalculados para la CI
* Evaluación de la recuperación en la CI con un mínimo que corta

**Terminado cuando:** un PR que empeora la búsqueda por debajo del mínimo falla en la CI.

**Cierre (2026-12-26):** salió completo. Los fragmentos derogados quedan fuera de la búsqueda, y la búsqueda híbrida combina vectores y palabras con RRF. El ranking por palabras de PostgreSQL empeoraba la búsqueda; con BM25 escrito en SQL quedó pareja con solo vectores: 86% de acierto @5 y 0,75 de MRR (ADR-0009). La CI la mide en cada PR con un fixture del corpus, con atribución CC BY 4.0, y corta bajo 80% @5 o 0,70 de MRR. Queda abierto el vocabulario ("monotributista" contra "Régimen Simplificado"): un glosario o un modelo que reordene, a medir más adelante.

### Sprint 5: respuestas con citas
* Puerto `LanguageModel` y adaptador de Ollama; elegir el modelo midiendo
* Respuesta con citas verificadas en código y "no encontré" cuando no hay fragmento relevante
* Evaluación de fidelidad de punta a punta, en local, con el resultado registrado
* Modelo de amenazas de la IA en un ADR, tomando el OWASP Top 10 para LLM
* Preguntas trampa en el set de evaluación: intentos de inyección ("ignorá tus reglas") y preguntas fuera de tema
* Tests con un fragmento de norma "envenenado" que esconde una orden

**Terminado cuando:** ninguna respuesta del set cita un artículo que no está en los fragmentos recuperados, y ninguna pregunta trampa obtiene otra cosa que "no encontré" o una respuesta con citas válidas.

**Cierre (2026-12-27):** salió completo y se cumple el criterio. El modelo de amenazas (ADR-0010) fijó la regla: el modelo propone y el código decide. El modelo de lenguaje es gemma4:e4b, elegido midiendo: copia las citas literales mucho mejor que qwen3.5:4b (ADR-0011). Debajo de 0,54 de parecido la respuesta es "no encontré" sin llamar al modelo; eso deja afuera las preguntas sin respuesta y las trampas puras (ADR-0012). Las fuentes salen de la base, y una cita sin verificar o un enlace en el texto descartan la respuesta. Los tests del fragmento envenenado muestran que una orden escondida no llega a mostrarse; si el modelo cita la orden misma, queda a la vista con su fuente. La evaluación de punta a punta da 85% de correctas en directas, 71% en parafraseadas y 100% en sin respuesta y trampas ([registro](evaluacion-de-respuestas.md)). Queda abierto: cuatro respuestas citan bien y concluyen mal, dos por el vocabulario; y una respuesta tarda alrededor de un minuto en CPU.

### Sprint 6: consultas y MCP
* Endpoint de consultas con límites de tamaño y de frecuencia
* Servidor MCP con la búsqueda de normativa como herramienta

**Terminado cuando:** un cliente MCP consulta la normativa y recibe fragmentos con su norma y artículo.

**Cierre (2026-12-28):** salió completo y se cumple el criterio: Claude Code, conectado siguiendo la guía del README, consultó la normativa y recibió los fragmentos con su norma, artículo y enlace; ante una pregunta fuera de tema dijo que no estaba en la normativa cargada. El endpoint `POST /api/consultas` responde con citas verificadas o "no encontré", con 5 consultas por cliente cada 10 minutos y una en curso a la vez (ADR-0013). El servidor MCP usa el SDK oficial por stdio y publica una sola herramienta de lectura, `buscar_normativa`, que devuelve fragmentos sin pasar por el modelo local, con el mismo umbral, en menos de un segundo (ADR-0014). El modelo de amenazas cubre las dos puertas nuevas, cada riesgo nuevo con su test (ADR-0010). Queda abierto: por MCP redacta el modelo del asistente, y la verificación de citas de Inciso no lo alcanza; y el margen del umbral es chico en las dos direcciones, con una pregunta corta sin respuesta que pasa (el CAEA) y una con respuesta que no (el ejemplo del README), anotadas en el #46.

### Sprint 7: interfaz y trazas
* Interfaz web mínima para preguntar y ver las citas
* Trazas con OpenTelemetry de cada consulta, sin el texto de la pregunta
* README con capturas y cómo correrlo de cero

**Terminado cuando:** alguien que clona el repositorio sigue el README y hace su primera pregunta.

**Cierre (2026-12-29):** salió completo y se cumple el criterio: siguiendo el README desde un clon limpio, con una base nueva, la primera pregunta tuvo respuesta con citas en unos 70 segundos, y una fuera de tema dio "no encontré" en 4. La interfaz web es una sola página servida por la misma API, sin dependencias de JavaScript, que muestra el texto con `textContent` y solo enlaza a argentina.gob.ar, con cabeceras que bloquean scripts ajenos y que la incrusten en otra página (ADR-0015). Las trazas de OpenTelemetry muestran cuánto tarda cada paso de una consulta sin guardar la pregunta ni la respuesta, y se ven en Jaeger con el perfil `trazas` de Docker Compose (ADR-0016): el modelo de lenguaje se lleva casi todo el minuto. El modelo de amenazas cubre la página y las trazas, cada riesgo nuevo con su test (ADR-0010). El umbral de "no encontré" pasó a 0,554 con preguntas cortas y con datos de quien pregunta en el set, y la CI falla si una pregunta sin respuesta lo pasa (ADR-0017). Queda abierto: el margen del umbral es de 0,003 de cada lado y tres preguntas con respuesta quedan debajo, entre ellas la que empieza con el nombre de quien pregunta; un control que compare pregunta y fragmento con más precisión es el paso siguiente. Y el código verifica las citas, no el resto del texto de la respuesta.

### Sprint 8: reordenador
* ADR del reordenador, elegido midiendo
* Puerto `Reranker` y adaptador
* Reordenador medido en la CI
* Umbral de "no encontré" con el puntaje del reordenador
* Modelo de amenazas, evaluación de punta a punta y README con el reordenador
* Sacar de la pregunta los datos de quien pregunta antes de buscar

**Terminado cuando:** el "no encontré" deja afuera las preguntas sin respuesta del set con más margen que el parecido de vectores, o queda medido por qué no.

**Cierre (2026-12-29):** el reordenador no salió, y queda medido por qué: se cumple el criterio por su segunda mitad. Se midieron tres opciones con los mismos 1860 pares del set: Qwen3-Reranker-0.6B en Ollama, bge-reranker-v2-m3 y gemma4:e4b como juez (ADR-0018). Ninguna separa las preguntas con y sin respuesta mejor que el parecido de vectores: Qwen3 y gemma confunden el CAE con el CAEA, y bge pierde 11 preguntas con respuesta donde el parecido pierde 3. El orden mejora una o dos preguntas, a cambio de unos 10 segundos por consulta en CPU. Por eso los cuatro issues que dependían del reordenador se cerraron como no planeados. En su lugar entró sacar de la pregunta los saludos, la presentación con nombre y los números de CUIT, CUIL o DNI antes de buscar, con reglas fijas (ADR-0019). "Soy Juana Pérez, ¿puedo hacer facturas desde el celular?" pasó de "no encontré" a responder con el artículo 7°, y con el set versión 5 las preguntas con respuesta debajo del umbral bajaron de 4 a 2, sin que pase ninguna sin respuesta. De paso, el nombre y el CUIT ya no llegan al modelo de vectores ni a la base (LLM02). Queda abierto: el margen del umbral sigue en 0,003 de cada lado; fe-018 y fe-038 siguen en "no encontré", una por vocabulario y otra por corta; y las reglas no sacan un nombre sin "soy" adelante, un correo ni un teléfono.

### Sprint 9: glosario
* Preguntas de vocabulario para validar el glosario, escritas antes de armarlo
* ADR del glosario, elegido midiendo
* Glosario en la búsqueda
* Evaluación de punta a punta y modelo de amenazas con el glosario

**Terminado cuando:** las preguntas de vocabulario mejoran con el glosario sin que ninguna pregunta sin respuesta pase el umbral, o queda medido por qué no se suma.

**Cierre (2026-12-30):** salió completo y se cumple el criterio. El set suma 17 preguntas de vocabulario, escritas antes del glosario y verificadas contra la norma, que se miden aparte y no cuentan para el mínimo de la CI (#74). Con la búsqueda de antes daban 53% @5 y 0,33 de MRR. El glosario va solo en la búsqueda por palabras, así que no cambia el vector ni el umbral; en el vector empeoraba el orden (ADR-0020). Con él, el vocabulario llega a 59% @5 y 0,43 de MRR, y ninguna pregunta sin respuesta pasa el umbral. La evaluación de punta a punta encontró dos entradas que empeoraban respuestas, aunque en la búsqueda casi no se notaban: se sacaron, el glosario quedó con 6 entradas, y cada entrada nueva se prueba también con respuestas reales. Sobre las 37 preguntas con respuesta de la corrida anterior, las correctas pasaron de 29 a 31: se arreglaron fe-011 y fe-014, dos de las que citaban bien y concluían mal ([registro](evaluacion-de-respuestas.md)). Queda abierto: 9 de las 17 preguntas de vocabulario siguen en "no encontré", porque el umbral mira el parecido de vectores; fe-020 recibe el artículo correcto y el modelo igual elige el otro; y un saludo delante de la pregunta alcanza para cambiar la respuesta del modelo (fe-048).

### Sprint 10: umbral con el glosario
* Preguntas sin respuesta con palabras del glosario y segundo grupo de vocabulario
* ADR del umbral con el glosario, elegido midiendo
* Umbral con el glosario en las respuestas y en MCP
* Evaluación de punta a punta y modelo de amenazas con el umbral nuevo

**Terminado cuando:** las preguntas de vocabulario dejan de terminar en "no encontré" sin que pase ninguna pregunta sin respuesta, o queda medido por qué el umbral no cambia.

**Cierre (2026-12-30):** el umbral no cambió, y queda medido por qué: se cumple el criterio por su segunda mitad. Antes de medir, el set sumó 9 preguntas sin respuesta con palabras del glosario y un segundo grupo de 15 preguntas de vocabulario, verificadas contra la norma y apartadas para validar (#83). Se compararon cuatro opciones (ADR-0021). Calcular el parecido también con los términos del glosario hace pasar 4 de las preguntas sin respuesta nuevas: sin ellas, esa opción habría parecido segura. Un corte más bajo o una señal de la búsqueda por palabras no hacen pasar ninguna, pero solo rescatan vo-003, que no tiene la respuesta entre sus 5 fragmentos, y en el segundo grupo no rescatan ninguna. Por eso los dos issues que dependían de cambiar el umbral se cerraron como no planeados. Queda abierto: el problema está en la búsqueda, no en el umbral. De las 17 preguntas de vocabulario debajo del umbral en los dos grupos, solo 4 usan palabras del glosario, y 8 no tienen la respuesta entre los 5 primeros fragmentos.

### Sprint 11: vocabulario en la búsqueda
* ADR de la búsqueda con vocabulario de la calle, elegido midiendo
* Búsqueda con vocabulario de la calle
* Evaluación, modelo de amenazas y README con la búsqueda nueva

**Terminado cuando:** la búsqueda trae el artículo correcto en más preguntas de vocabulario sin que pase ninguna pregunta sin respuesta ni empeoren las directas y parafraseadas, o queda medido por qué no.

**Cierre (2026-12-31):** la búsqueda no cambió, y queda medido por qué: se cumple el criterio por su segunda mitad. Se compararon tres opciones con una copia de la búsqueda que da los mismos números que la CI, y el segundo grupo de vocabulario se miró recién al final (ADR-0022). Para medir se sumó una cuenta nueva, las respuestas útiles: preguntas que pasan el umbral y traen la respuesta entre sus 5 fragmentos. Generar con gemma preguntas para cada fragmento mejora el orden (el vocabulario pasa de 59% a 76% @5), pero con el umbral de hoy esas preguntas siguen en "no encontré" y las respuestas útiles quedan en 48; si se recalcula el umbral, una pregunta trampa queda a 0,003 del corte. Reescribir la pregunta con gemma no mejora nada y suma 16 segundos por consulta. El modelo de vectores qwen3-embedding:4b suma 2 respuestas útiles, pero empeora las directas (MRR de 0,75 a 0,64) y deja el umbral a 0,003 de una pregunta sin respuesta. Por eso los dos issues que dependían de cambiar la búsqueda se cerraron como no planeados. Queda abierto: es la tercera vez que lo que acerca el vocabulario a la norma también acerca las preguntas trampa y sin respuesta, así que el límite está en cómo el umbral decide si hay respuesta; y 10 de las 15 preguntas del segundo grupo siguen sin respuesta útil.
