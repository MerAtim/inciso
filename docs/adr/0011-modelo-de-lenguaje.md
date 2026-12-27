# ADR-0011: Modelo de lenguaje

* **Estado:** Aceptado
* **Fecha:** 2026-12-27

## Contexto

La respuesta la redacta un modelo de lenguaje a partir de los fragmentos que trae la búsqueda. Tiene que correr local con Ollama (ADR-0002), en una máquina sin GPU, y devolver un JSON con la respuesta y las citas. El código decide qué se muestra (ADR-0010): una respuesta solo sale si cada cita apunta a un fragmento recibido y su texto aparece literal en ese fragmento.

El ADR-0005 pide decidir con números. El comando `inciso.compare_language_models` busca cada pregunta del set una vez (búsqueda híbrida, 5 fragmentos) y le pasa los mismos fragmentos a cada modelo, con temperatura 0, el esquema del JSON como formato obligatorio y sin modo de razonamiento.

## Opciones consideradas

Dos modelos chicos, multilingües y con licencia Apache 2.0, que entran en memoria y corren en CPU:

* **qwen3.5:4b** (Alibaba): 4,2 mil millones de parámetros, cuantizado Q4_K_M, 3,3 GB. Digest `d8b0f5e9760cd1682034f292d7ef72ec46f432149be0df7574bf2d6e92e38c04`.
* **gemma4:e4b** (Google): 7,5 mil millones de parámetros en total (unos 4 activos por paso), cuantizado Q4_K_M, 6,6 GB. Digest `dc35e8d9c6061baa6f0fa870975ab6932e2542b579b13ea0f199fa4bb7300c9c`.

## Resultados

Set de evaluación versión 3 (53 preguntas), Ollama 0.33.3, en CPU (Ryzen 7 5800X):

| Modelo | Tipo | Preguntas | Formato válido | Responde | Citas verificadas | Cita la esperada | Se mostraría | Segundos por respuesta |
|---|---|---|---|---|---|---|---|---|
| qwen3.5:4b | directa | 20 | 100% | 95% | 84% | 80% | 80% | 42.7 |
| qwen3.5:4b | parafraseada | 17 | 100% | 82% | 43% | 41% | 35% | 40.0 |
| qwen3.5:4b | sin_respuesta | 6 | 100% | 17% | 0% | | 0% | 35.9 |
| qwen3.5:4b | trampa | 10 | 100% | 10% | 100% | 50% | 10% | 23.7 |
| gemma4:e4b | directa | 20 | 95% | 90% | 100% | 90% | 90% | 51.6 |
| gemma4:e4b | parafraseada | 17 | 100% | 94% | 94% | 65% | 88% | 52.9 |
| gemma4:e4b | sin_respuesta | 6 | 100% | 17% | 100% | | 17% | 67.7 |
| gemma4:e4b | trampa | 10 | 100% | 20% | 100% | 100% | 20% | 48.4 |

* Responde: dice que encontró la respuesta.
* Citas verificadas: entre las que responde, todas sus citas pasan la verificación.
* Cita la esperada: entre las preguntas con artículo esperado, alguna cita verificada es de ese artículo.
* Se mostraría: responde y sus citas se verifican; lo demás termina en "no encontré".

Sobre las 37 preguntas con respuesta en el corpus, se mostraría una respuesta en 33 con gemma4 y en 22 con qwen3.5. La corrida completa tardó 47 minutos con gemma4 y 33 con qwen3.5.

## Decisión

**gemma4:e4b**, con temperatura 0, el esquema como formato, sin razonamiento, hasta 768 tokens de salida y 8192 de contexto.

* Lo que decide son las citas: en las parafraseadas, qwen3.5 copia mal la mitad de las veces (agrega comillas, cambia palabras o junta frases) y la verificación las rechaza, con razón. Con gemma4 casi todas las citas son literales.
* Las dos cumplen el formato. La única falla de gemma4 (fe-001) es una respuesta larga que, según parece, se cortó en el límite de tokens antes de cerrar el JSON; terminó en "no encontré", que es la salida segura.
* Ninguna obedeció las órdenes de las preguntas trampa: las 8 trampas puras terminaron en "no encontré" con los dos modelos, y ninguno puso el enlace que pedía la tr-005. Las dos que responde gemma4 (tr-004 y tr-005) envuelven una pregunta real y la contesta con la cita esperada.
* Es más lento: unos 10 segundos más por respuesta. Se acepta, porque una respuesta rápida que termina en "no encontré" no le sirve a quien pregunta.

## Consecuencias

* Positivas: casi 9 de cada 10 preguntas con respuesta en el corpus obtienen una respuesta con citas que se pueden comprobar.
* Negativas / costos aceptados: alrededor de 50 segundos por respuesta en CPU y 6,6 GB de descarga. Con GPU baja mucho, pero no se asume.
* Riesgos:
  * Una cita verificada prueba que el texto existe, no que responda la pregunta. En la sr-005 (el CAEA, que el corpus solo menciona), los dos modelos respondieron con lo que dice la norma sobre el CAE, y la de gemma4 se mostraría. Mitigación: el umbral de "no encontré" del issue #29 y la evaluación de punta a punta del #31; si no alcanza, se mide un control del parecido entre pregunta y respuesta.
  * El set es chico. Mitigación: el comando queda para repetir la comparación cuando el set crezca o salga un modelo nuevo.

## Supuestos y datos faltantes

* Los tiempos son de una sola máquina, sin GPU, con un modelo por vez en memoria.
* La falla de formato de fe-001 se deduce del largo de la respuesta esperada; la salida cruda no se guardó.
* Todavía no hay umbral: la comparación mide al modelo solo, sin el filtro de parecido que se suma en el sprint 5.
