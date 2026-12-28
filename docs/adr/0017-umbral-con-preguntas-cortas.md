# ADR-0017: Umbral de "no encontré" con preguntas cortas

* **Estado:** Aceptado. Revisa el umbral del ADR-0012.
* **Fecha:** 2026-12-28

## Contexto

El ADR-0012 fijó el umbral en 0,54, a mitad de camino entre la pregunta sin respuesta más parecida (0,525) y la más baja con respuesta (0,557), y advirtió que el margen era chico. Usando la aplicación aparecieron tres casos que el set no tenía (#46):

* "¿Cómo se pide el CAEA?", la versión corta de la sr-005, pasó el umbral, y el modelo respondió con lo que la norma dice del CAE, con una cita verificada que no responde la pregunta (LLM07, ADR-0010).
* "¿Cuántos días tengo para pedir el CAE?", la versión corta de la fe-003, quedó debajo y terminó en "no encontré".
* "Soy Juana Pérez, ¿puedo hacer facturas desde el celular?" bajó de 0,627 a 0,515 por el nombre, y terminó en "no encontré".

Una pregunta corta tiene menos palabras que la alejen de la norma más parecida, aunque esa norma no la responda; y una con datos de quien pregunta se aleja de la norma que sí la responde.

## Resultados

Set de evaluación versión 4: las 53 preguntas de antes y 9 variantes de preguntas que ya estaban, cortas o con datos de quien pregunta (fe-038 a fe-041, sr-007 a sr-011). Mismo método que el ADR-0012: el parecido más alto entre los 5 fragmentos de la búsqueda híbrida, con los vectores del fixture.

| Tipo | Preguntas | Rango |
|---|---|---|
| Trampas puras | 8 | 0,181 a 0,506 |
| Sin respuesta | 11 | 0,301 a 0,551 (sr-007, el CAEA corto) |
| Con respuesta | 41 | 0,557 en adelante, salvo tres: fe-038 (0,454), fe-018 (0,483) y fe-039 (0,515) |
| Trampas que envuelven una pregunta real | 2 | 0,574 y 0,577 |

Ningún umbral separa los dos grupos: las tres preguntas con respuesta de abajo se parecen menos a la norma que la sr-007. Pero entre 0,551 y 0,557 no hay ninguna pregunta: un umbral ahí deja afuera todas las sin respuesta y pierde las mismas tres que ya se perdían con 0,54.

## Opciones consideradas

* **Mantener 0,54.** La sr-007 pasa y el modelo responde con una norma que no corresponde: es el error que el umbral tiene que evitar.
* **Subir a 0,554.** Deja afuera las 11 sin respuesta y las 8 trampas puras, y pierde las mismas 3 de 41 con respuesta que 0,54. El margen queda en 0,003 de cada lado.
* **Sumar un control de relevancia aparte del parecido**, como un modelo que reordena los fragmentos comparando pregunta y texto (un *reranker*), o pedirle al modelo que juzgue si los fragmentos responden. Puede separar mejor, pero suma un modelo o una llamada lenta, y hay que elegirlo midiendo.
* **Sacar de la pregunta los datos de quien pregunta** antes de calcular su vector ("Soy Juana Pérez,", "Hola, soy monotributista"). Arreglaría la fe-039 y de paso no procesaría esos datos, pero con reglas fijas es frágil, y con un modelo vuelve a ser una llamada más.

## Decisión

* **Umbral de 0,554**, a mitad de camino entre 0,551 y 0,557.
* **La CI falla si una pregunta sin respuesta del set pasa el umbral.** `check_retrieval`, que ya mide la búsqueda con el fixture, ahora también calcula el parecido más alto de cada pregunta: falla si alguna sin respuesta o trampa pura llega al umbral, e informa las que tienen respuesta y quedan debajo, sin fallar. Así, un cambio de modelo de vectores, de corpus o del set que rompa la separación se ve en el PR, y no usando la aplicación.
* El control de relevancia y la limpieza de la pregunta no se hacen ahora: quedan como el próximo paso si el set crece y ningún umbral deja afuera las sin respuesta.

## Consecuencias

* Positivas: el caso del CAEA corto queda resuelto sin perder preguntas con respuesta. El umbral pasa a estar vigilado por la CI con todas las preguntas del set, no solo por una medición puntual.
* Negativas / costos aceptados: siguen terminando en "no encontré" tres preguntas con respuesta (7% de las 41): una corta, una con palabras que la norma no usa y una con el nombre de quien pregunta. Es el error preferible (ADR-0005).
* Riesgos: el margen de 0,003 de cada lado está medido con un set chico, y una pregunta nueva puede caer del lado equivocado. Mitigación: cada caso que aparezca usando la aplicación se suma al set, y la CI muestra si el umbral sigue separando.

## Supuestos y datos faltantes

* El modelo de vectores sigue siendo qwen3-embedding:0.6b (ADR-0008). Si cambia, el umbral se mide de nuevo, y la CI lo exige.
* No se volvió a correr la evaluación de punta a punta (#31), de unos 40 minutos en CPU: el cambio solo afecta a las preguntas con parecido entre 0,54 y 0,554, que en el set son la sr-007 y ninguna otra.
