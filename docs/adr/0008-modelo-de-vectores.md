# ADR-0008: Modelo de vectores

* **Estado:** Aceptado
* **Fecha:** 2026-12-26

## Contexto

La búsqueda convierte cada fragmento de la normativa y cada pregunta en un vector, y trae los fragmentos más parecidos. El modelo que calcula esos vectores define qué tan bien se encuentran las respuestas, sobre todo cuando la pregunta no usa las palabras de la norma. Tiene que correr local con Ollama (ADR-0002) y entender español.

El ADR-0005 pide decidir con números. La medición usa el set de evaluación (`backend/evaluation/questions.toml`, 43 preguntas) y el comando `inciso.compare_embeddings`: para cada pregunta, si la disposición correcta aparece entre los primeros resultados.

## Opciones consideradas

Tres modelos multilingües disponibles en Ollama, cada uno con los prefijos que recomienda su ficha:

* **bge-m3** (BAAI, licencia MIT): 1024 dimensiones, sin prefijos.
* **embeddinggemma** (Google, términos de uso de Gemma): 768 dimensiones, con prefijos para preguntas y documentos.
* **qwen3-embedding:0.6b** (Alibaba, Apache 2.0): 1024 dimensiones, con una instrucción para las preguntas.

## Resultados

Los 286 fragmentos del corpus, con los títulos del capítulo delante del texto, en CPU. Sobre las 37 preguntas que tienen respuesta en el corpus:

| Modelo | Acierto @1 | Acierto @5 | MRR | Parafraseadas @1 |
|---|---|---|---|---|
| bge-m3 | 49% (18) | 81% (30) | 0.61 | 8 de 17 |
| embeddinggemma | 62% (23) | 84% (31) | 0.73 | 9 de 17 |
| qwen3-embedding:0.6b | **65% (24)** | **84% (31)** | **0.74** | **11 de 17** |

Acierto @k: la respuesta está entre los primeros k artículos. MRR: promedio de 1/puesto; premia que salga más arriba.

Para decir "no encontré" (ADR-0005), el parecido del primer resultado tiene que ser más bajo en las 6 preguntas sin respuesta que en las que la tienen:

| Modelo | Máximo sin respuesta | Preguntas con respuesta por encima de ese máximo |
|---|---|---|
| bge-m3 | 0.550 | 37 de 37, pero la más baja da 0.555: no hay margen para un umbral |
| embeddinggemma | 0.499 | 28 de 37 |
| qwen3-embedding:0.6b | 0.525 | **36 de 37**, con margen |

Tiempos: el corpus completo tardó 50 a 100 s con embeddinggemma, 60 a 180 s con bge-m3 y 130 a 240 s con qwen3, según la corrida. Una pregunta tarda menos de 0,2 s con cualquiera.

## Decisión

**qwen3-embedding:0.6b**, con la instrucción en inglés que recomienda su ficha para las preguntas, y los títulos del capítulo delante del texto de cada fragmento.

* En aciertos queda primero, pero a una o dos preguntas de embeddinggemma: con 37 preguntas, esa diferencia puede ser casualidad.
* Lo que decide es la separación: es el único que deja un margen claro para fijar el umbral de "no encontré".
* La licencia Apache 2.0 no agrega condiciones de uso, como sí lo hacen los términos de Gemma.
* Los títulos ayudan con los tres modelos (con qwen3, de 60% a 65% @1 en directas), así que quedan.

## Consecuencias

* Positivas: la mejor base para el umbral de "no encontré" y para las preguntas parafraseadas.
* Negativas / costos aceptados: es el más lento para vectorizar el corpus, de 2 a 4 minutos. Solo pasa al ingerir, y la reingesta saltea las normas sin cambios (ADR-0007).
* Riesgos: el set es chico y la elección puede cambiar al crecer. Mitigación: el comando queda para repetir la comparación; se vuelve a correr cuando el set sume preguntas o aparezca un modelo nuevo.

## Lo que mostró la medición, para el sprint 4

* **Los tres modelos fallan en casi las mismas preguntas**, así que el problema no es el modelo:
  * "Monotributista" no aparece en la norma, que dice "Régimen Simplificado". La búsqueda por palabras o un glosario de sinónimos puede resolverlo.
  * Los artículos 34 y 35 de la RG 4291 modifican otras resoluciones y citan párrafos enteros sobre factura electrónica: se parecen a casi cualquier pregunta y desplazan a la respuesta.
* **Ollama limita el contexto a 2048 tokens** aunque el modelo admita más. El fragmento más largo (2683 caracteres) entra con margen; si se agrandan los fragmentos, hay que medirlo.

## Supuestos y datos faltantes

* El umbral concreto de "no encontré" se fija en el sprint 5, con las preguntas trampa sumadas al set.
* Los tiempos son de una sola máquina, sin GPU, y variaron entre corridas.
* Los números son de la versión 1 del set. En la versión 2, la fe-012 (sanciones) suma como respuesta el artículo 25 de la RG 4290, que dice qué puede hacer el organismo ante incumplimientos.
