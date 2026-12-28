# ADR-0016: Trazas con OpenTelemetry

* **Estado:** Aceptado
* **Fecha:** 2026-12-28

## Contexto

Una consulta tarda cerca de un minuto en CPU, y el registro dice cuánto tardó en total pero no dónde se fue el tiempo. Las trazas lo muestran: un tramo (un pedazo de la traza con su inicio y su duración) por la consulta y uno por cada paso, por el endpoint y por MCP.

El ADR-0010 (LLM02) pide que las trazas no guarden la pregunta: puede traer datos personales, y la respuesta los repite.

## Opciones consideradas

### Cómo se crean los tramos

* **Envolver cada puerto con una versión que abre un tramo** (el patrón decorador). Los casos de uso no cambian ni dependen de OpenTelemetry, como pide el ADR-0001. Se arma en la raíz de composición, solo si las trazas están activadas.
* **Llamar a la API de OpenTelemetry dentro de los casos de uso.** Más directo, pero mete una biblioteca de afuera en la capa de aplicación.
* **Instrumentación automática de FastAPI y del SDK de MCP.** Los dos ya traen tramos propios, pero no controlamos qué guardan: un cambio de versión podría sumar el cuerpo del pedido.

### A dónde se mandan

* **A la consola**, para ver una consulta en desarrollo sin levantar nada.
* **Por OTLP** (el protocolo estándar de OpenTelemetry) **sobre HTTP a Jaeger**, en el compose con un perfil propio: no arranca con `docker compose up`. Su interfaz muestra cada traza como una línea de tiempo.
* **A un servicio en la nube** (Grafana Cloud, Honeycomb). Las trazas saldrían de la máquina, al contrario del ADR-0002, que mantiene todo local.

## Decisión

* **Decoradores en `inciso.tracing`** para el modelo de vectores, el índice de fragmentos, la búsqueda, el modelo de lenguaje y los dos casos de uso de entrada. Un tramo raíz `inciso.consulta`, con `inciso.entrada` igual a `http` o `mcp`, y uno por paso: vector de la pregunta, búsqueda por vectores, búsqueda por palabras, lectura de fragmentos y modelo de lenguaje.
* **Qué lleva cada tramo:** largo de la pregunta, límites, cantidad de fragmentos, parecido más alto, modelo, largo de la salida, resultado, motivo y cantidad de citas. Los modelos usan los atributos estándar de IA de OpenTelemetry (`gen_ai.request.model`, `gen_ai.operation.name`). **Nunca el texto** de la pregunta, de la respuesta ni de los fragmentos.
* **De un error se guarda el tipo, no el mensaje** (`error.type`, sin el evento de la excepción): el mensaje puede repetir lo que se pidió.
* **Solo tramos propios:** el proveedor no se registra como global, así que los tramos de FastAPI y del SDK de MCP no se exportan.
* **`INCISO_TRACING`**: `off` por defecto, `console` (a la salida de errores, porque en el servidor MCP la estándar es del protocolo) u `otlp` a `INCISO_OTLP_ENDPOINT`, por defecto el Jaeger local.
* **Jaeger 2.23.0 fijado por digest**, con los puertos solo en `127.0.0.1` y los datos en memoria.
* Dependencias nuevas: `opentelemetry-sdk` y `opentelemetry-exporter-otlp-proto-http` 1.46.2 (Apache 2.0). La API ya venía con FastAPI y MCP.

## Consecuencias

* Positivas: se ve dónde se va el tiempo. En la prueba real, de 58 s, el modelo de lenguaje tomó 57,95 s y la búsqueda completa 0,09 s. Los casos de uso no cambiaron. Un test recorre todos los tramos de una consulta con datos personales y comprueba que no aparecen.
* Negativas / costos aceptados: cada paso nuevo necesita su decorador. Sin el tramo HTTP de FastAPI no se ve el tiempo de red ni de validación, que es mínimo frente al del modelo.
* Riesgos: que un atributo nuevo meta texto de la pregunta. Mitigación: el test de los tramos falla si aparece, y se probó metiéndolo a propósito.

## Supuestos y datos faltantes

* Con un solo proceso, Jaeger en memoria alcanza. Si hubiera varias instancias o hiciera falta guardar historial, se revisa el almacenamiento.
* No se mide el costo de las trazas activadas: frente a un minuto de modelo, es despreciable.
