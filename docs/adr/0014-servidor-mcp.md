# ADR-0014: Servidor MCP con la búsqueda de normativa

* **Estado:** Aceptado
* **Fecha:** 2026-12-28

## Contexto

La fase 4 expone la búsqueda de normativa por MCP (Model Context Protocol, el protocolo con el que un asistente como Claude o Copilot usa herramientas externas), para consultarla desde cualquier cliente compatible. Hay que decidir con qué se implementa, por qué transporte se conecta el cliente y qué herramientas se publican. El ADR-0010 pide una sola herramienta, de lectura (principio 5, LLM03).

## Opciones consideradas

### Implementación

* **SDK oficial de Python (`mcp` 2.4.1, MIT).** Lo mantienen los autores del protocolo y sigue sus versiones. Ya usa httpx2, Starlette y uvicorn, que el proyecto tiene. Suma jsonschema, pyjwt con cryptography, opentelemetry-api, sse-starlette y python-multipart, que el servidor local no usa.
* **Implementación propia de JSON-RPC sobre stdio.** Sin dependencias nuevas, pero habría que mantener a mano la negociación de versiones, los esquemas y los cambios del protocolo.
* **`fastmcp` 4.2.11 (Apache 2.0), de terceros.** Más funciones (composición de servidores, proxies, autenticación) de las que hacen falta para una herramienta, y otra fuente de cambios que seguir.

### Transporte

* **stdio.** El cliente lanza el servidor como un proceso en la misma máquina y le habla por la entrada y la salida estándar. Sin puertos abiertos ni autenticación: quien lo usa ya tiene acceso a la máquina.
* **Streamable HTTP.** Sirve para clientes remotos, pero abre un puerto público: necesita autenticación (OAuth, según el protocolo), límites como los del ADR-0013 y una revisión del modelo de amenazas.

### Herramientas

* **Una sola, `buscar_normativa`, que devuelve fragmentos sin pasar por el modelo de lenguaje.** La búsqueda tarda milisegundos y el modelo del cliente, más grande que el local, redacta la respuesta.
* **Una herramienta que responda con el caso de uso completo.** Tarda cerca de un minuto en CPU, más de lo que esperan muchos clientes, y agrega un modelo chico entre la norma y un modelo que probablemente responda mejor.
* **Varias herramientas** (por norma, por artículo, listar normas). Ningún caso de uso las pide todavía, y cada una agranda lo que hay que revisar.

## Decisión

* **SDK oficial** (`MCPServer`), fijado en el uv.lock como el resto de las dependencias.
* **Transporte stdio**, con un comando `uv run python -m inciso.mcp_server` que el cliente lanza. HTTP queda para cuando la API se publique, con su propio ADR.
* **Una herramienta: `buscar_normativa`.**
  * Recibe `pregunta` (texto, de 1 a 1000 caracteres, el mismo límite del ADR-0012) y `cantidad` (de 1 a 5, 5 por defecto). No más de 5: el umbral se midió con el parecido más alto entre 5 fragmentos, y con más fragmentos ese máximo puede subir y dejar pasar preguntas sin respuesta.
  * Usa la misma búsqueda híbrida del endpoint (ADR-0009) y el mismo umbral de "no encontré" (ADR-0012, revisado en el ADR-0017): si ningún fragmento lo pasa, devuelve la lista vacía y lo dice, para que el cliente no redacte con normas que no tienen que ver.
  * Devuelve una salida estructurada, con esquema: por fragmento, la norma, el artículo, el anexo, el texto completo guardado y el enlace a argentina.gob.ar; y el aviso de que la información es orientativa (ADR-0005).
  * Se anota como de solo lectura, idempotente y de mundo cerrado (`read_only_hint`, `idempotent_hint`, `open_world_hint=False`).
  * Su descripción le pide al modelo del cliente citar el texto tal cual y dar el enlace.
* **Dónde vive:** la herramienta, en la capa api de answering, junto al endpoint y sin lógica propia; la búsqueda con el umbral, en un caso de uso de answering (`FindFragments`), porque el umbral de "no encontré" es de ese módulo. El comando arma las piezas, como `inciso.ask`. Por stdio, la salida estándar es del protocolo: los registros van a la salida de errores y no guardan la pregunta (ADR-0010).

## Consecuencias

* Positivas: cualquier cliente MCP consulta la normativa en milisegundos, sin el minuto de CPU del modelo local. Una herramienta de lectura, sin acceso a nada más, es fácil de revisar.
* Negativas / costos aceptados: la respuesta la redacta el modelo del cliente, y la verificación de citas de Inciso (ADR-0010, principio 2) no lo alcanza: el cliente puede citar mal o concluir mal. Inciso garantiza que los fragmentos y los enlaces son los de la norma, no lo que el cliente haga con ellos. El SDK suma dependencias que el servidor local no usa.
* Riesgos: los fragmentos entran al contexto del modelo del cliente; si una norma escondiera una orden, llegaría a otro modelo sin los controles de Inciso. Mitigación: una sola fuente oficial (ADR-0006) y la huella de cada norma. El modelo de amenazas se actualiza con esto en el #43.

## Supuestos y datos faltantes

* La herramienta necesita la base y Ollama corriendo (la pregunta se convierte en vector). Si Ollama no responde, la herramienta devuelve un error claro, no una lista vacía.
* No se midió cómo usan los clientes la herramienta (si citan bien, si piden más fragmentos). Se ve con la guía probada del #44.
