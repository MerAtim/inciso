# Inciso

Asistente que responde preguntas sobre la normativa de facturación electrónica argentina y **cita el artículo y el inciso de donde sale cada respuesta**. Si no encuentra la respuesta en la normativa, lo dice en vez de inventarla.

Estado: en desarrollo, fase 3 del [roadmap](docs/roadmap.md): responde con citas verificadas desde la terminal.

## Por qué

La normativa de facturación está repartida en muchas resoluciones que se modifican entre sí. Un asistente de IA general responde con seguridad aunque no sepa. Inciso busca primero en el texto oficial, responde solo con lo que encontró y muestra la cita para que cualquiera la verifique.

Las respuestas son orientativas y no reemplazan el consejo de un contador.

## Cómo funciona

* **Búsqueda:** la normativa se parte en fragmentos que respetan su estructura (artículo, inciso) y se indexa en PostgreSQL con pgvector, para buscar por significado y por palabras ([ADR-0003](docs/adr/0003-postgresql-con-pgvector.md)).
* **Modelos locales:** los modelos de IA corren en la propia máquina con Ollama, sin costo y sin que la pregunta salga de ahí. El código los usa detrás de puertos, así que cambiar de modelo es cambiar un adaptador ([ADR-0002](docs/adr/0002-modelos-de-ia-locales-con-ollama.md)).
* **Citas verificadas y evaluación:** cada cita se comprueba en código contra los fragmentos recuperados, y un set de preguntas mide la calidad en cada cambio ([ADR-0005](docs/adr/0005-respuestas-con-citas-y-evaluacion.md)).

## Stack

* **Backend:** Python 3.15, FastAPI, Pydantic v2, SQLAlchemy 2, `uv`.
* **Datos:** PostgreSQL 18 con pgvector.
* **IA:** Ollama (embeddings y modelo de lenguaje).
* **Calidad:** pytest, ruff, mypy estricto, import-linter (capas de Clean Architecture), GitHub Actions.

Decisiones y su porqué: [docs/adr](docs/adr/README.md).

## Desarrollo

Requisitos: Python 3.15, [uv](https://docs.astral.sh/uv/), Docker y [Ollama](https://ollama.com).

```bash
git config core.hooksPath .githooks       # validación de commits y ramas
cp .env.example .env                      # completar POSTGRES_PASSWORD
docker compose up --detach --wait db      # PostgreSQL con pgvector

cd backend
uv sync
uv run alembic upgrade head              # crea las tablas (ADR-0007)
uv run python -m inciso.dev_server       # http://127.0.0.1:8000/api/docs
uv run python -m inciso.download_corpus  # normativa en data/corpus (unos 40 s)
uv run python -m inciso.ingest_corpus --from-dir ../data/corpus   # la divide y la guarda en la base
ollama pull qwen3-embedding:0.6b
uv run python -m inciso.embed_corpus     # vectores de los fragmentos nuevos (unos 4 min la primera vez)
```

La descarga respeta el `robots.txt` de argentina.gob.ar y espera 10 segundos entre pedidos. Las normas del corpus están en [corpus.toml](backend/src/inciso/normativa/corpus.toml); la fuente y sus condiciones de uso, en el [ADR-0006](docs/adr/0006-fuente-y-corpus-inicial-de-la-normativa.md).

Chequeos (los mismos que corre la CI):

```bash
scripts/check-backend.sh all              # formato, estilo, tipos, capas y tests
```

Los tests de integración corren contra la base y Ollama locales; la CI corre los de la base. Los de Ollama se activan con su variable y necesitan el modelo descargado:

```bash
ollama pull bge-m3
cd backend
INCISO_OLLAMA_URL=http://127.0.0.1:11434 uv run pytest -m integration
```

Para comparar modelos de vectores con el set de evaluación ([ADR-0008](docs/adr/0008-modelo-de-vectores.md)), con Ollama corriendo y los modelos descargados:

```bash
uv run python -m inciso.compare_embeddings --model qwen3-embedding:0.6b --model bge-m3 --details ../data/detalle.json
```

Para medir la búsqueda contra la base, en sus tres modos: solo vectores, solo palabras e híbrida ([ADR-0009](docs/adr/0009-busqueda-hibrida.md)). Necesita los vectores del corpus y Ollama corriendo:

```bash
uv run python -m inciso.evaluate_search --details ../data/busqueda.json
```

La CI mide la búsqueda con un fixture: los fragmentos del corpus con sus vectores y los de las preguntas, en `backend/evaluation/fixture.json`. Lo carga en la base y falla si la búsqueda híbrida baja del mínimo, sin Ollama ni descarga. Hay que regenerarlo cuando cambian el corpus, el modelo o las preguntas:

```bash
uv run python -m inciso.export_fixture    # base con corpus y vectores, y Ollama
uv run python -m inciso.check_retrieval   # el chequeo de la CI, también en scripts/check-backend.sh retrieval
```

Los textos del fixture provienen de argentina.gob.ar, bajo la licencia [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.es); la atribución va dentro del archivo.

Para comparar modelos de lenguaje ([ADR-0011](docs/adr/0011-modelo-de-lenguaje.md)): cada pregunta del set se busca una vez y sus 5 fragmentos van a cada modelo. Mide si respeta el formato, si sus citas se verifican y si dice "no encontré" por su cuenta. En CPU tarda alrededor de 50 segundos por respuesta:

```bash
ollama pull gemma4:e4b
uv run python -m inciso.compare_language_models --model qwen3.5:4b --model gemma4:e4b --details ../data/llm.json
```

Para hacer una pregunta desde la terminal: responde con citas verificadas o dice "no encontré" ([ADR-0012](docs/adr/0012-umbral-de-no-encontre-y-limites.md)). Necesita la base con el corpus y Ollama con los dos modelos:

```bash
ollama pull gemma4:e4b
uv run python -m inciso.ask "¿Cuántos días tengo para pedir el CAE?"
```

Con la API corriendo (`inciso.dev_server`), la misma pregunta va por HTTP. Responde el texto con sus fuentes, o `"found": false` con el motivo; una pregunta vacía o de más de 1000 caracteres da 422:

```bash
curl -X POST http://127.0.0.1:8000/api/consultas -H "Content-Type: application/json" \
  -d '{"question": "¿Cuántos días tengo para pedir el CAE?"}'
```

Con la API corriendo, la interfaz está en http://127.0.0.1:8000/: una página para preguntar y ver la respuesta con sus citas, o "no encontré" con el motivo. La sirve la misma API, sin otro servidor ni dependencias de JavaScript ([ADR-0015](docs/adr/0015-interfaz-web.md)).

Sus tests manejan un navegador real con Playwright. Sin el navegador instalado se saltean en local; la CI siempre los corre. Para instalarlo (unos 330 MB):

```bash
uv run playwright install chromium --only-shell
```

El endpoint acepta 5 consultas por cliente cada 10 minutos (después, 429) y una consulta en curso a la vez (si hay otra, 503). Los dos tienen `Retry-After` y se cambian en el `.env` ([ADR-0013](docs/adr/0013-limite-de-frecuencia-y-simultaneas.md)).

Para ver dónde se va el tiempo de cada consulta, con trazas de OpenTelemetry ([ADR-0016](docs/adr/0016-trazas-con-opentelemetry.md)): un tramo por paso, con sus tiempos y sin el texto de la pregunta. Con `INCISO_TRACING=console` salen por la salida de errores; con `otlp`, van a Jaeger:

```bash
docker compose --profile trazas up --detach jaeger   # visor en http://127.0.0.1:16686
INCISO_TRACING=otlp uv run python -m inciso.dev_server
```

Para evaluar las respuestas de punta a punta: corre todo el set por el caso de uso completo, con el modelo real, y dice por pregunta si respondió citando lo esperado o dijo "no encontré", y por qué. El último resultado está registrado en [docs/evaluacion-de-respuestas.md](docs/evaluacion-de-respuestas.md). Tarda alrededor de 40 minutos en CPU:

```bash
uv run python -m inciso.evaluate_answers --details ../data/respuestas.json
```

## Usarlo desde un asistente (MCP)

Inciso publica la búsqueda como herramienta MCP, el protocolo con el que un asistente usa herramientas externas ([ADR-0014](docs/adr/0014-servidor-mcp.md)). La herramienta, `buscar_normativa`, recibe una pregunta y devuelve hasta 5 fragmentos de la normativa vigente, cada uno con su norma, artículo, texto completo y enlace a argentina.gob.ar. Redacta el modelo del asistente; Inciso no usa su modelo de lenguaje para esto, así que responde en menos de un segundo.

El asistente lanza el servidor en la misma máquina y le habla por stdio: no se abre ningún puerto.

**Antes de conectarlo:**

* El `.env` completo y la base levantada (`docker compose up --detach --wait db`), con fragmentos y vectores: el corpus entero (ver Desarrollo) o, para probar, el fixture de la CI, que se carga con `uv run python -m inciso.check_retrieval` desde `backend/`.
* Ollama corriendo con el modelo de vectores: `ollama pull qwen3-embedding:0.6b`. El modelo de lenguaje no hace falta.

**En Claude Code**, con la ruta absoluta a `backend/` (en Windows, con barras `/`):

```bash
claude mcp add inciso -- uv --directory /ruta/a/inciso/backend run python -m inciso.mcp_server
```

Otros clientes usan la misma orden en su configuración: el comando `uv` con esos argumentos. `--directory` hace que el servidor corra desde `backend/`, que es donde encuentra el `.env`.

**Para probarlo**, pedile al asistente algo como: "Usá buscar_normativa: ¿cuántos días antes o después de la fecha de la factura puedo pedir el CAE?". La herramienta devuelve el artículo 9° de la RG 4291/2018 y el 5° de la RG 4367/2018, con sus enlaces, y el asistente responde citándolos. Si la pregunta no tiene que ver con la normativa cargada, devuelve `encontrado: false` y la descripción de la herramienta le pide al asistente que no responda de memoria.

**Si algo falla:**

* "El servidor de modelos no está disponible": Ollama no está corriendo, o no tiene el modelo de vectores.
* El asistente no puede iniciar el servidor: revisá la ruta de `--directory`, y que `uv` esté en el PATH del asistente; si no, poné la ruta completa de `uv`.
* Error de conexión a la base: la base no está levantada, o el `.env` no tiene `INCISO_DATABASE_URL`.

Si el asistente usa un modelo en la nube, la pregunta y los fragmentos salen de tu máquina hacia ese servicio ([ADR-0010](docs/adr/0010-modelo-de-amenazas-de-la-ia.md)).

## Convenciones

* Commits: Conventional Commits con la descripción en español. Se validan con un hook local y en la CI.
* Ramas: `<tipo>/<descripción>` en español sin tildes, integradas por PR con rebase ([ADR-0004](docs/adr/0004-estrategia-de-ramas.md)).
