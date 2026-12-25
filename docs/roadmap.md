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
* [ ] Chequeo de salud de Ollama en readiness
* [ ] Publicar el repositorio y proteger `main`: PR obligatorio, CI en verde, historial lineal

## Fase 1: ingesta de la normativa
* [ ] Elegir el corpus inicial: las resoluciones generales de facturación electrónica más consultadas
* [ ] Confirmar las condiciones de reutilización de los textos de la fuente oficial
* [ ] Descarga reproducible con la URL oficial y la fecha de cada norma
* [ ] División en fragmentos que respeta la estructura (artículo, inciso), con tests
* [ ] Modelo de datos: norma, fragmento, vector y modelo con que se calculó (migraciones con Alembic)

## Fase 2: búsqueda y evaluación de la recuperación (ADR-0005)
* [ ] Puerto `EmbeddingModel` y adaptador de Ollama; elegir el modelo midiendo (ADR propio)
* [ ] Búsqueda híbrida: vectores más palabras, con filtro por vigencia
* [ ] Set de evaluación versionado: preguntas con la norma y el artículo que las responden, y preguntas sin respuesta en el corpus
* [ ] Evaluación de la recuperación en la CI con vectores precalculados y un mínimo que corta

## Fase 3: respuestas con citas
* [ ] Puerto `LanguageModel` y adaptador de Ollama; elegir el modelo midiendo
* [ ] Respuesta con citas verificadas en código; "no encontré" cuando no hay fragmento relevante
* [ ] Evaluación de fidelidad de punta a punta, en local, con el resultado registrado
* [ ] Endpoint de consultas con límites de tamaño y de frecuencia

## Fase 4: servidor MCP
* [ ] Exponer la búsqueda de normativa como herramienta MCP, para usarla desde cualquier cliente compatible

## Fase 5: interfaz y observabilidad
* [ ] Interfaz web mínima para preguntar y ver las citas
* [ ] Trazas con OpenTelemetry de cada consulta: búsqueda, modelo, tiempos (sin el texto de la pregunta)
