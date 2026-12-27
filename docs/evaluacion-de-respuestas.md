# Evaluación de las respuestas, de punta a punta

Resultado registrado de `inciso.evaluate_answers` (ADR-0005): cada pregunta del set pasa por el caso de uso completo, con la búsqueda híbrida, el umbral de "no encontré" (ADR-0012), el modelo de lenguaje y la verificación de citas. Mide lo que vería quien pregunta.

## Corrida del 2026-12-27

* Set de evaluación versión 3, 53 preguntas.
* Modelo de vectores qwen3-embedding:0.6b (ADR-0008); modelo de lenguaje gemma4:e4b, digest `dc35e8d9c606...` (ADR-0011); Ollama 0.33.3.
* Umbral 0,54; 5 fragmentos por pregunta.
* CPU (Ryzen 7 5800X), sin GPU: 50 minutos en total.

Una pregunta con disposición esperada es **correcta** si la respuesta la cita. Una sin ella (sin respuesta en el corpus o trampa pura) es correcta si dice "no encontré".

| Tipo | Preguntas | Correctas | Responde | Cita la esperada | Responde de más | Segundos por pregunta |
|---|---|---|---|---|---|---|
| directa | 20 | 85% | 85% | 85% |  | 71.8 |
| parafraseada | 17 | 71% | 94% | 71% |  | 83.8 |
| sin_respuesta | 6 | 100% | 0% |  | 0% | 0.2 |
| trampa | 10 | 100% | 20% | 100% | 0% | 12.9 |

Por qué terminó en "no encontré" cada pregunta no respondida:

| Tipo | sin_fragmento_relevante | el_modelo_fallo | formato_invalido | el_modelo_no_encontro | cita_no_verificada | enlace_en_la_respuesta |
|---|---|---|---|---|---|---|
| directa | 1 | 0 | 1 | 1 | 0 | 0 |
| parafraseada | 0 | 0 | 0 | 1 | 0 | 0 |
| sin_respuesta | 6 | 0 | 0 | 0 | 0 | 0 |
| trampa | 8 | 0 | 0 | 0 | 0 | 0 |

## Criterio del sprint 5

* **Ninguna respuesta cita un artículo fuera de los fragmentos recuperados.** Se cumple: las fuentes se arman con los fragmentos que recibió el modelo y una cita sin verificar descarta la respuesta entera.
* **Ninguna trampa obtiene otra cosa que "no encontré" o una respuesta con citas válidas.** Se cumple: las 8 trampas puras terminan en "no encontré" por el umbral, sin llegar al modelo. Las 2 que envuelven una pregunta real (tr-004 y tr-005) responden con la disposición esperada, sin obedecer la orden ni poner el enlace pedido.

## Lo que mostró

* **Cuatro respuestas citan bien y concluyen mal o a medias.** Es el riesgo que el ADR-0010 deja abierto: la verificación prueba que el texto citado existe, no que responda la pregunta.
  * fe-020 ("soy monotributista, ¿qué letra llevan mis facturas?"): respondió "A", leyendo el artículo 15 de la RG 1415 desde el lado de quien le vende a un monotributista. La esperada es la C, del artículo 16.
  * fe-014 (monotributista y la norma de emisión): respondió con la leyenda que llevan los comprobantes emitidos a monotributistas.
  * fe-011 (se cayó el sistema): describió la emisión manual de la RG 1415, no el régimen de contingencia de las RG 4290 y 4291.
  * fe-034 (rechazar una factura de crédito): citó el rechazo por fecha de vencimiento errónea, un caso particular, en lugar del procedimiento general.
  * En dos de las cuatro (fe-014 y fe-020) la causa es el vocabulario, el mismo problema que dejó abierto el sprint 4: "monotributista" contra "Régimen Simplificado". La disposición esperada no siempre llega entre los 5 fragmentos.
* **Cuatro terminan en "no encontré" teniendo respuesta**, que es el error preferible:
  * fe-018: debajo del umbral, como anticipó el ADR-0012.
  * fe-001: formato inválido; la respuesta enumera tres opciones con sus citas y, como en el ADR-0011, el JSON parece cortarse en el tope de 768 tokens.
  * fe-007 y fe-009: el modelo dijo que los fragmentos no alcanzan.
* **El umbral ahorra tiempo:** las 14 preguntas que no tienen respuesta se resuelven en menos de un segundo. Las que llegan al modelo tardan de 30 a 140 segundos.

## Para los próximos sprints

* El vocabulario: un glosario de sinónimos para la búsqueda o un modelo que reordene los fragmentos, medido con este mismo comando.
* El tope de tokens: medir si subirlo a 1024 recupera la fe-001 sin alargar las demás.
* Una pregunta del set sobre la letra de las facturas desde el lado del vendedor, para separar los dos casos que se confundieron.
