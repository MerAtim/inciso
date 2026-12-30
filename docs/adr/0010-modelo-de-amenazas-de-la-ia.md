# ADR-0010: Modelo de amenazas de la IA

* **Estado:** Aceptado
* **Fecha:** 2026-12-26
* **Revisado:** 2026-12-28, con el endpoint de consultas y el servidor MCP (#43), y el mismo día con la interfaz web y las trazas (#56)

## Contexto

En el sprint 5, Inciso suma un modelo de lenguaje que redacta respuestas a partir de los fragmentos encontrados (ADR-0005). Un modelo de lenguaje no distingue con seguridad entre las instrucciones de quien lo programó y un texto que solo tenía que leer: cualquier texto que entra en su contexto puede cambiar lo que hace. Y una respuesta fiscal equivocada pero convincente puede llevar a emitir mal un comprobante.

Este ADR repasa las amenazas antes de escribir el código que arma la respuesta, porque varias defensas son decisiones de diseño y no parches. Toma como lista de referencia el OWASP Top 10 for LLM Applications 2026.

### Qué se protege

* **La exactitud de las respuestas.** Es el activo principal: quien consulta confía en que lo citado dice lo que la respuesta afirma.
* **Los datos de quien consulta.** Una pregunta puede traer su CUIT, su actividad o sus montos.
* **El servicio.** Que siga respondiendo, en una máquina con CPU y sin presupuesto.

### Por dónde entra texto al modelo

| Entrada | Quién la controla | Confianza |
|---|---|---|
| Instrucciones del sistema | El repositorio | Confiable, y pública: no guarda secretos |
| Pregunta | Quien consulta, cualquiera | Ninguna |
| Fragmentos recuperados | argentina.gob.ar, por la descarga y el parser | Media: la fuente es oficial, pero su texto se trata como dato, nunca como orden |

El modelo no tiene herramientas: recibe texto y devuelve texto. No consulta la base, no navega y no escribe en ningún lado.

### Por dónde se llega a Inciso (revisión del 2026-12-28)

| Puerta | Quién la usa | Qué recibe |
|---|---|---|
| `POST /api/consultas` (ADR-0013) | Cualquier cliente HTTP | La respuesta del modelo local, con citas verificadas, o "no encontré" |
| Servidor MCP por stdio (ADR-0014) | Un asistente que el usuario corre en su máquina y que lanza el servidor | Fragmentos guardados, sin pasar por el modelo local: los redacta el modelo del asistente |
| Comandos (`inciso.ask` y otros) | Quien tiene acceso a la máquina | Lo mismo que el endpoint |
| Página web en `/` (ADR-0015) | Cualquiera con un navegador | La respuesta del endpoint, puesta en la página como texto |

Por MCP, Inciso es la fuente de texto del modelo de otro: los fragmentos entran a un contexto que Inciso no controla, y la verificación de citas no alcanza a esa respuesta.

La página es la primera puerta en la que el texto del modelo llega a un navegador, que ejecuta lo que reconoce como código. Las trazas (ADR-0016) no son una puerta sino una salida nueva: guardan datos de cada consulta en otro lugar que el registro, y Jaeger los muestra a quien llegue a su puerto.

## Decisión

Cinco principios de diseño, y después cada riesgo de la lista con su defensa.

### Principios

1. **El modelo propone, el código decide.** El modelo devuelve la respuesta en un formato estructurado, con las citas como referencias a los fragmentos que recibió (su número y el texto citado). El código verifica cada cita: el fragmento tiene que estar entre los recuperados y el texto citado tiene que existir en él. Si algo no se verifica, la respuesta es "no encontré". Una inyección que logra cambiar lo que el modelo escribe todavía tiene que pasar esa verificación.
2. **"No encontré" es la salida por defecto.** Se responde solo si la búsqueda trae un fragmento con parecido sobre el umbral (fijado midiendo con el set, ADR-0005), si la salida del modelo tiene el formato pedido y si todas sus citas se verifican. Cualquier falla termina en "no encontré", nunca en una respuesta sin citas.
3. **Lo que se muestra como fuente sale de la base, no del modelo.** El nombre de la norma, el artículo, el texto citado y el enlace a argentina.gob.ar se arman con los datos guardados del fragmento. El modelo solo elige cuál citar: no puede inventar un enlace ni una norma.
4. **Los textos son datos.** La pregunta y los fragmentos van delimitados y marcados como contenido a leer, separados de las instrucciones. No alcanza como defensa, porque un modelo puede obedecerlos igual: por eso existe el principio 1. Pero reduce cuántas veces pasa.
5. **Sin capacidades que no hagan falta.** El modelo no tiene herramientas ni acceso a nada. El servidor MCP expone solo la búsqueda, de lectura, y solo por stdio: no abre puertos.

### Riesgos

| Riesgo (OWASP 2026) | Cómo aplica a Inciso | Defensa | Cómo se comprueba |
|---|---|---|---|
| LLM01 Prompt Injection | Directa: "ignorá tus reglas" en la pregunta. Indirecta: una orden escondida en un fragmento, si la fuente o el parser la dejan pasar. | Principios 1 a 4. La pregunta no puede sumar fragmentos ni cambiar cuáles se recuperan más allá de la búsqueda. | Preguntas trampa en el set (#27). Tests con un fragmento envenenado y un modelo falso que obedece (#30). Evaluación de punta a punta (#31). |
| LLM01 por MCP: inyección indirecta en el asistente | Una orden escondida en un fragmento llega al modelo del asistente, que no tiene los controles de Inciso. | Una sola fuente oficial y la huella de cada norma (ADR-0006). La herramienta devuelve solo el texto guardado, cada fragmento con su enlace y el aviso, para que se vea de dónde sale. Su descripción pide citar el texto tal cual. Lo que el asistente haga con el texto no depende de Inciso. | Test de que un fragmento envenenado llega sin cambios, con su enlace y el aviso (#43). |
| LLM02 Sensitive Information Disclosure | La pregunta puede traer datos personales. | Modelos locales: nada sale de la máquina (ADR-0002). El contexto de cada consulta tiene solo esa pregunta y fragmentos públicos: no hay historial ni datos de otras consultas. Los registros y las trazas no guardan el texto de la pregunta: los tramos llevan solo largos, cantidades, modelo y resultado, y de un error, su tipo y no su mensaje (ADR-0016). Jaeger escucha solo en la máquina local. La búsqueda saca de la pregunta el nombre con que se presenta y los números de CUIT, CUIL o DNI antes de calcular el vector y de buscar por palabras; el modelo de lenguaje, local, recibe la pregunta entera (ADR-0019). Por MCP, la pregunta y los fragmentos pasan al asistente: si su modelo es remoto, salen de la máquina por decisión de quien lo usa, no de Inciso. Los errores no muestran detalles internos. | Tests de que el registro no contiene la pregunta: en el caso de uso (#29), en el endpoint (#39), en la búsqueda (#42) y en las llamadas rechazadas por MCP, que registra el SDK (#43). Test de que un error inesperado por MCP no muestra su detalle (#43). Test de que ningún tramo de una consulta con nombre y CUIT los contiene, ni el de un error cuyo mensaje repite la pregunta (#55). Test de que el compose publica sus puertos solo en 127.0.0.1 (#56). Tests de que el nombre y el CUIT no llegan al modelo de vectores ni a la búsqueda por palabras, y de que la situación fiscal no se borra (#71). |
| LLM03 Excessive Agency | Casi no aplica: el modelo no actúa. | Principio 5. | Revisión en cada PR que sume una herramienta o un permiso. Test de que el servidor MCP publica una sola herramienta, anotada como de solo lectura y de mundo cerrado (#42). |
| LLM04 Supply Chain | Los modelos de Ollama, las dependencias de Python, la imagen de la base y las acciones de la CI. | uv.lock, Dependabot, imágenes y acciones fijadas por hash, gitleaks (fase 0). Las imágenes de la base y de Jaeger van por digest. Playwright y su navegador se usan solo en los tests; la página no carga nada de otro dominio. Cada medición registra el modelo exacto con su versión. | La CI de cada PR. El ADR de la elección del modelo registra nombre, versión y huella (#28). |
| LLM05 Data and Model Poisoning | No se entrena ningún modelo. Lo que se puede envenenar es el corpus. | Una sola fuente oficial (ADR-0006). La descarga valida el formato y la huella de cada norma avisa si el texto cambió. La evaluación detecta si la búsqueda empeora. Principio 4: un fragmento envenenado no da órdenes. | El fixture y el mínimo de la CI (ADR-0009). Tests del fragmento envenenado (#30). |
| LLM06 Unbounded Consumption | Preguntas enormes o muchas preguntas seguidas dejan la CPU ocupada para todos. | Límites desde el principio, con valores iniciales que se ajustan midiendo: pregunta de hasta 1000 caracteres, 5 fragmentos como máximo en el contexto (2000 caracteres cada uno), tope de largo de la respuesta y tiempo máximo por pedido al modelo. En el endpoint, 5 consultas por cliente cada 10 minutos y una en curso a la vez (ADR-0013). Por MCP no hay límite de frecuencia: lo usa una sola persona en su máquina y no llama al modelo local; la pregunta y la cantidad de fragmentos tienen tope. | Tests de cada límite en el caso de uso (#29), en el endpoint, con 429 y 503 (#39, #40), y en la herramienta MCP (#42). |
| LLM07 Misinformation | El riesgo central: una respuesta segura y equivocada. | Principios 1 a 3, umbral de relevancia, solo normas vigentes. Junto a la respuesta se muestra el texto citado, para que se pueda leer la fuente. Cada respuesta aclara que es orientativa y no reemplaza el consejo de un contador (ADR-0005); en la página, el aviso está siempre a la vista y cada fuente muestra el texto citado. Por MCP, la herramienta aplica el mismo umbral, para que el asistente no reciba normas que no tienen que ver, y cada resultado lleva el aviso. El glosario de sinónimos (ADR-0020) solo suma términos a la búsqueda por palabras: no cambia el parecido de vectores con que se decide el umbral, así que no puede hacer pasar una pregunta sin respuesta; cada entrada anota de dónde sale y se mide antes de sumarse. | Evaluación de fidelidad de punta a punta, con el resultado registrado (#31, repetida con el glosario en el #77). Tests del umbral y del aviso en la herramienta MCP (#42). Tests de que la página muestra el aviso antes de preguntar y la cita de cada fuente (#54). Tests de que el glosario no llega al vector y de que cada término de la norma está en el corpus; la CI falla si una pregunta sin respuesta pasa el umbral con el glosario puesto (#76). El texto de la respuesta no se verifica: ver los riesgos que quedan. |
| LLM08 Hidden Context Exposure | Que alguien logre ver lo que el modelo tiene en su contexto. | No hay nada oculto que valga la pena: las instrucciones están en el repositorio y los fragmentos son públicos. La regla es que siga así: nunca poner en el contexto secretos ni datos de otra consulta. | Revisión en cada PR que cambie lo que entra al contexto. |
| LLM09 Vector and Embedding Weaknesses | Mezclar vectores de modelos distintos, o que entren documentos de otra fuente. | Cada vector guarda su modelo y la búsqueda compara solo los del mismo (ADR-0007). Solo el comando de ingesta escribe fragmentos. No hay datos de distintos usuarios en la base. | Tests de integración de la búsqueda por modelo (ADR-0009). |
| LLM10 Improper Output Handling | La salida del modelo se muestra en la interfaz web y se devuelve por la API y por MCP. | La salida se valida contra un esquema estricto y se descarta si no lo cumple (principio 2). La interfaz la muestra como texto, nunca como HTML, con una CSP sin scripts en línea como segunda capa (ADR-0015). Los enlaces salen de la base (principio 3). El endpoint y MCP devuelven datos con esquema (OpenAPI y salida estructurada), no HTML. | Tests del formato inválido (#29). Contrato OpenAPI verificado en la CI y tests de la salida exacta del endpoint (#39) y de MCP (#42). Tests en un navegador real: una respuesta con HTML se ve como texto y no se ejecuta, y la CSP bloquea el código en línea aunque se cuele HTML; se rompió cada defensa a propósito para ver fallar su test (#54). Test de que la página no usa `innerHTML` ni código en línea (#54). |

### Riesgos web de la interfaz (revisión del 2026-12-28)

La lista de OWASP para modelos de lenguaje no cubre los riesgos de cualquier página. Estos son los que aplican a la de Inciso:

| Riesgo | Cómo aplica | Defensa | Cómo se comprueba |
|---|---|---|---|
| XSS (código ejecutado en la página) | La respuesta, las fuentes y el aviso vienen de la API, y parte los escribió el modelo. | LLM10: todo entra como texto, y la CSP no deja correr scripts en línea ni de otro dominio. | Los tests de LLM10 (#54). |
| Clickjacking (la página dentro de un marco ajeno, para engañar al usuario) | Otra página podría mostrar Inciso con algo encima y hacer creer otra cosa. | CSP con `frame-ancestors 'none'`. | Test en el navegador de que la página no carga dentro de un marco, y falla si se saca la regla (#56). |
| CSRF (otra página manda pedidos en nombre del visitante) | Una página ajena podría gastar el límite de consultas de quien la visita. No hay sesión ni datos que robar. | El endpoint acepta solo JSON, que el navegador no deja mandar a otro dominio sin CORS, y CORS no está habilitado. | Tests de que texto, formularios y pedidos sin tipo dan 422 sin consultar, y de que no hay permiso CORS para otro origen (#56). |
| Enlaces engañosos | Un enlace `javascript:` o a otro sitio con nombre de norma, o una pestaña nueva que cambia la de origen. | Los enlaces salen de la base y se usan solo si empiezan con `https://www.argentina.gob.ar/`, con `rel="noopener noreferrer"`. | Test en el navegador de que una fuente con otro enlace no se vuelve link (#54). |
| Tipo de archivo y referencia | Que el navegador interprete un archivo como otro tipo, o que la URL viaje a otro sitio al seguir un enlace. | `X-Content-Type-Options: nosniff` y `Referrer-Policy: no-referrer` en todas las respuestas. | Test de las cabeceras de la página, sus archivos y la API (#54). |

## Consecuencias

* **Positivas:** una inyección exitosa puede cambiar cómo está redactada una respuesta, pero no puede hacer citar algo que no está en los fragmentos ni mostrar un enlace inventado. Cada riesgo tiene un test o un chequeo que lo cubre.
* **Negativas / costos aceptados:** más respuestas de "no encontré". Exigir un formato estructurado a un modelo chico puede fallar seguido; eso cuenta en la elección del modelo (#28).
* **Riesgo que queda:** una respuesta con citas válidas que interpreta mal el artículo citado. La verificación prueba que el texto citado existe, no que la conclusión sea correcta. Se mitiga mostrando el texto citado y con la evaluación de fidelidad, no se elimina.
* **Riesgo que queda, visto en los tests del fragmento envenenado (#30):** si una orden llegara a un fragmento, el modelo puede citar la orden misma, y esa cita se verifica porque el texto existe. Lo que se muestra es el texto guardado, con la orden a la vista y su fuente: quien lee ve de dónde salió. La defensa de fondo es que el corpus tenga una sola fuente oficial, con la huella de cada norma (ADR-0006).
* **Riesgo que queda, por MCP:** el asistente puede citar mal o concluir mal con fragmentos correctos, y una orden escondida en un fragmento le llegaría sin los controles de Inciso. Inciso responde por los fragmentos y los enlaces, no por la respuesta del asistente (ADR-0014).
* **Riesgo que queda, en el umbral (ADR-0017):** una pregunta corta sin respuesta puede parecerse a una norma más que una con respuesta, y una con datos de quien pregunta se aleja de la que la responde. El umbral separa las del set con un margen chico, y la CI falla si deja pasar alguna sin respuesta.
* **Riesgo que queda, en el endpoint:** varias personas detrás de una misma IP comparten el límite, y alguien con muchas IP lo esquiva; el tope de consultas simultáneas sigue protegiendo la CPU (ADR-0013).
* **Riesgo que queda: el texto de la respuesta no se verifica, solo sus citas.** Un dato de memoria del modelo pasaría al lado de una cita real que le da credibilidad (LLM07). Se mitiga con el texto citado a la vista y el aviso; no tiene todavía un chequeo automático. El caso que lo hizo notar, "Facturador Móvil" en la prueba de la interfaz (#54), resultó no ser un invento: el nombre está en el mismo artículo, en la oración que sigue a la citada (revisado en el #46). Muestra el otro lado del mismo límite: la cita que se ve puede ser más corta que lo que sostiene la respuesta, y quien la lee puede creer que falta el respaldo.
* **Riesgo que queda, en las trazas:** si alguien apunta `INCISO_OTLP_ENDPOINT` a un servicio en la nube, las trazas salen de la máquina. No llevan texto de la pregunta ni de la respuesta, pero sí cuándo se consultó y cuánto tardó.
* Este modelo se revisa cuando cambie la superficie: MCP por HTTP, una herramienta nueva, un modelo pago, o la página servida en otro dominio que la API (ADR-0015).

## Referencias

* OWASP GenAI Security Project, Top 10 for LLM Applications 2026: `https://genai.owasp.org/top-10-for-llm-applications-2026/`, consultado el 2026-12-26.
* ADR-0002 (modelos locales), ADR-0005 (citas y evaluación), ADR-0006 (fuente del corpus), ADR-0007 (esquema), ADR-0009 (búsqueda híbrida), ADR-0013 (límites del endpoint), ADR-0014 (servidor MCP), ADR-0015 (interfaz web), ADR-0016 (trazas).
