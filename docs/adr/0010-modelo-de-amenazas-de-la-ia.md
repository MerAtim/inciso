# ADR-0010: Modelo de amenazas de la IA

* **Estado:** Aceptado
* **Fecha:** 2026-12-26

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

## Decisión

Cinco principios de diseño, y después cada riesgo de la lista con su defensa.

### Principios

1. **El modelo propone, el código decide.** El modelo devuelve la respuesta en un formato estructurado, con las citas como referencias a los fragmentos que recibió (su número y el texto citado). El código verifica cada cita: el fragmento tiene que estar entre los recuperados y el texto citado tiene que existir en él. Si algo no se verifica, la respuesta es "no encontré". Una inyección que logra cambiar lo que el modelo escribe todavía tiene que pasar esa verificación.
2. **"No encontré" es la salida por defecto.** Se responde solo si la búsqueda trae un fragmento con parecido sobre el umbral (fijado midiendo con el set, ADR-0005), si la salida del modelo tiene el formato pedido y si todas sus citas se verifican. Cualquier falla termina en "no encontré", nunca en una respuesta sin citas.
3. **Lo que se muestra como fuente sale de la base, no del modelo.** El nombre de la norma, el artículo, el texto citado y el enlace a argentina.gob.ar se arman con los datos guardados del fragmento. El modelo solo elige cuál citar: no puede inventar un enlace ni una norma.
4. **Los textos son datos.** La pregunta y los fragmentos van delimitados y marcados como contenido a leer, separados de las instrucciones. No alcanza como defensa, porque un modelo puede obedecerlos igual: por eso existe el principio 1. Pero reduce cuántas veces pasa.
5. **Sin capacidades que no hagan falta.** El modelo no tiene herramientas ni acceso a nada. El servidor MCP del sprint 6 expone solo la búsqueda, de lectura.

### Riesgos

| Riesgo (OWASP 2026) | Cómo aplica a Inciso | Defensa | Cómo se comprueba |
|---|---|---|---|
| LLM01 Prompt Injection | Directa: "ignorá tus reglas" en la pregunta. Indirecta: una orden escondida en un fragmento, si la fuente o el parser la dejan pasar. | Principios 1 a 4. La pregunta no puede sumar fragmentos ni cambiar cuáles se recuperan más allá de la búsqueda. | Preguntas trampa en el set (#27). Tests con un fragmento envenenado y un modelo falso que obedece (#30). Evaluación de punta a punta (#31). |
| LLM02 Sensitive Information Disclosure | La pregunta puede traer datos personales. | Modelos locales: nada sale de la máquina (ADR-0002). El contexto de cada consulta tiene solo esa pregunta y fragmentos públicos: no hay historial ni datos de otras consultas. Los registros y las trazas no guardan el texto de la pregunta. | Test de que el registro de una consulta no contiene la pregunta (#29). Trazas sin la pregunta (sprint 7). |
| LLM03 Excessive Agency | Casi no aplica: el modelo no actúa. | Principio 5. | Revisión en cada PR que sume una herramienta o un permiso; el servidor MCP sale con una sola herramienta de lectura (sprint 6). |
| LLM04 Supply Chain | Los modelos de Ollama, las dependencias de Python, la imagen de la base y las acciones de la CI. | uv.lock, Dependabot, imagen y acciones fijadas por hash, gitleaks (fase 0). Cada medición registra el modelo exacto con su versión. | La CI de cada PR. El ADR de la elección del modelo registra nombre, versión y huella (#28). |
| LLM05 Data and Model Poisoning | No se entrena ningún modelo. Lo que se puede envenenar es el corpus. | Una sola fuente oficial (ADR-0006). La descarga valida el formato y la huella de cada norma avisa si el texto cambió. La evaluación detecta si la búsqueda empeora. Principio 4: un fragmento envenenado no da órdenes. | El fixture y el mínimo de la CI (ADR-0009). Tests del fragmento envenenado (#30). |
| LLM06 Unbounded Consumption | Preguntas enormes o muchas preguntas seguidas dejan la CPU ocupada para todos. | Límites desde el principio, con valores iniciales que se ajustan midiendo: pregunta de hasta 1000 caracteres, 5 fragmentos como máximo en el contexto (2000 caracteres cada uno), tope de largo de la respuesta y tiempo máximo por pedido al modelo. Límite de frecuencia por cliente en el endpoint. | Tests de cada límite en el caso de uso (#29) y en el endpoint (sprint 6). |
| LLM07 Misinformation | El riesgo central: una respuesta segura y equivocada. | Principios 1 a 3, umbral de relevancia, solo normas vigentes. Junto a la respuesta se muestra el texto citado, para que se pueda leer la fuente. Cada respuesta aclara que es orientativa y no reemplaza el consejo de un contador (ADR-0005). | Evaluación de fidelidad de punta a punta, con el resultado registrado (#31). |
| LLM08 Hidden Context Exposure | Que alguien logre ver lo que el modelo tiene en su contexto. | No hay nada oculto que valga la pena: las instrucciones están en el repositorio y los fragmentos son públicos. La regla es que siga así: nunca poner en el contexto secretos ni datos de otra consulta. | Revisión en cada PR que cambie lo que entra al contexto. |
| LLM09 Vector and Embedding Weaknesses | Mezclar vectores de modelos distintos, o que entren documentos de otra fuente. | Cada vector guarda su modelo y la búsqueda compara solo los del mismo (ADR-0007). Solo el comando de ingesta escribe fragmentos. No hay datos de distintos usuarios en la base. | Tests de integración de la búsqueda por modelo (ADR-0009). |
| LLM10 Improper Output Handling | La salida del modelo se muestra en la interfaz web y se devuelve por la API y por MCP. | La salida se valida contra un esquema estricto y se descarta si no lo cumple (principio 2). La interfaz la muestra como texto, nunca como HTML. Los enlaces salen de la base (principio 3). | Tests del formato inválido (#29). Test de que la interfaz escapa la respuesta (sprint 7). |

## Consecuencias

* **Positivas:** una inyección exitosa puede cambiar cómo está redactada una respuesta, pero no puede hacer citar algo que no está en los fragmentos ni mostrar un enlace inventado. Cada riesgo tiene un test o un chequeo que lo cubre.
* **Negativas / costos aceptados:** más respuestas de "no encontré". Exigir un formato estructurado a un modelo chico puede fallar seguido; eso cuenta en la elección del modelo (#28).
* **Riesgo que queda:** una respuesta con citas válidas que interpreta mal el artículo citado. La verificación prueba que el texto citado existe, no que la conclusión sea correcta. Se mitiga mostrando el texto citado y con la evaluación de fidelidad, no se elimina.
* **Riesgo que queda, visto en los tests del fragmento envenenado (#30):** si una orden llegara a un fragmento, el modelo puede citar la orden misma, y esa cita se verifica porque el texto existe. Lo que se muestra es el texto guardado, con la orden a la vista y su fuente: quien lee ve de dónde salió. La defensa de fondo es que el corpus tenga una sola fuente oficial, con la huella de cada norma (ADR-0006).
* Este modelo se revisa cuando cambie la superficie: el endpoint (sprint 6), la interfaz (sprint 7), una herramienta nueva o un modelo pago.

## Referencias

* OWASP GenAI Security Project, Top 10 for LLM Applications 2026: `https://genai.owasp.org/top-10-for-llm-applications-2026/`, consultado el 2026-12-26.
* ADR-0002 (modelos locales), ADR-0005 (citas y evaluación), ADR-0006 (fuente del corpus), ADR-0007 (esquema), ADR-0009 (búsqueda híbrida).
