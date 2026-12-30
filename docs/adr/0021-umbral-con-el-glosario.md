# ADR-0021: Umbral de "no encontré" con el glosario

* **Estado:** Aceptado
* **Fecha:** 2026-12-30

## Contexto

El glosario agrega los términos de la norma solo en la búsqueda por palabras (ADR-0020). El umbral de "no encontré" mira otra cosa: el parecido de vectores más alto entre los 5 primeros fragmentos, con 0,554 como corte (ADR-0017). Por eso el glosario no lo mueve, y 9 de las 17 preguntas de vocabulario terminan en "no encontré" sin llegar al modelo.

Este ADR decide, midiendo, si el umbral puede usar el glosario sin hacer pasar preguntas sin respuesta (#84). El riesgo es concreto: "¿Cuánto paga un monotributista por mes?" no tiene respuesta en el corpus, pero con "Régimen Simplificado" agregado se parece más a la norma.

## Opciones consideradas

* **A. Vector con el glosario.** Se calcula también el parecido de la pregunta con los términos del glosario agregados, y para el umbral se usa el mayor de los dos. El orden de los fragmentos no cambia. Se midieron dos variantes: el mayor parecido entre los mismos 5 fragmentos, y entre cualquier fragmento.
* **B. Umbral más bajo con el glosario.** Si la pregunta tiene una palabra del glosario, el corte baja.
* **C. Señal de la búsqueda por palabras.** Se acepta con un corte más bajo si alguno de los 5 fragmentos tiene un término de la norma de una entrada del glosario que la pregunta usa.
* **D. Dejar el umbral como está.**

## Método

* El set versión 7, con los fragmentos y vectores del fixture, igual que la CI, y la búsqueda híbrida con el glosario (ADR-0020).
* La opción A necesita un vector más por pregunta, que el fixture no tiene: se calculó con qwen3-embedding:0.6b en Ollama, el mismo modelo del fixture.
* Las opciones se compararon sobre todo el set menos el segundo grupo de vocabulario (vu-001 a vu-015). Ese grupo se escribió antes de esta medición y se miró solo al final, para validar (#83).
* Las preguntas sin respuesta son las 22 sin respuesta y las trampas sin pregunta real. Entre ellas, 12 usan palabras del glosario: sr-001, sr-009, sr-013 y las 9 que sumó el #83 (sr-014 a sr-022).
* Para cada opción se cuentan las sin respuesta que pasan (tienen que ser ninguna), las preguntas con respuesta que quedan debajo en cada grupo, y cuáles se rescatan.

## Resultados

Con el umbral de hoy quedan debajo: 1 directa (fe-018), 1 parafraseada (fe-038), 9 de 17 de vocabulario y 8 de 15 del segundo grupo. La sin respuesta más alta es sr-007 (0,551); entre las que usan palabras del glosario, sr-001 (0,513).

| Opción | Sin respuesta que pasan | Vocabulario debajo | Rescata |
|---|---|---|---|
| D. Como está | ninguna | 9 de 17 | |
| A. Vector con el glosario (las dos variantes) | 4: sr-014 (0,581), sr-016 (0,570), sr-017 (0,662), sr-022 (0,674) | 8 de 17 | vo-003 |
| B. Corte de 0,53 con el glosario | ninguna | 8 de 17 | vo-003 |
| B. Corte de 0,514 con el glosario | ninguna, con 0,001 de margen sobre sr-001 | 7 de 17 | vo-003, vo-014 |
| C. Señal por palabras, corte de 0,52 | ninguna | 8 de 17 | vo-003 |
| C. Señal por palabras, corte de 0,50 | 1: sr-001 | 7 de 17 | vo-003, vo-014 |

En el segundo grupo, ninguna opción rescata una pregunta sin hacer pasar una sin respuesta. La única que rescata una (vu-015) es C con corte de 0,48, y ahí pasa sr-001.

Lo que muestran los casos:

* **El vector con el glosario acerca justo las preguntas que no tienen respuesta.** "¿Puedo pagar el monotributo desde el celular?" (sr-017) pasa de 0,475 a 0,662, y "Se me rompió el celular, ¿cómo recupero mi clave fiscal?" (sr-022), de 0,452 a 0,674. Los términos de la norma se parecen a la norma aunque la pregunta sea de otro tema. Sin las preguntas del #83, esta opción habría parecido segura: con las tres sin respuesta que había antes, ninguna pasaba.
* **La señal por palabras no distingue nada.** Las 12 sin respuesta con palabras del glosario la tienen todas. Es circular: el glosario agrega esos términos a la búsqueda por palabras, así que los fragmentos que trae suelen tenerlos. Por eso C da lo mismo que B.
* **El glosario no toca la mayoría de las preguntas que quedan debajo.** De las 9 de vocabulario debajo del umbral, solo 3 usan palabras del glosario (vo-003, vo-005, vo-014). Del segundo grupo, 1 de 8 (vu-015). Las demás hablan de la heladera, la báscula, los cartoneros o el cartelito del QR, palabras que el glosario no tiene.
* **Varias de las que quedan debajo tampoco tienen la respuesta entre los 5 fragmentos.** De las 17 de vocabulario que quedan debajo en los dos grupos, a 8 les pasa: vo-003, vo-006, vo-010, vo-012, vu-001, vu-003, vu-006 y vu-013. Ahí "no encontré" es lo correcto, porque el modelo recibiría fragmentos que no responden. vo-003, la única que rescatan B y C con un margen razonable, es una de ellas.

## Decisión

**El umbral queda como está:** el parecido de vectores de la pregunta sin el glosario, con corte en 0,554 (ADR-0017).

* La opción A hace pasar 4 preguntas sin respuesta. Queda descartada.
* B y C no hacen pasar ninguna, pero con un margen razonable rescatan solo vo-003, que no tiene la respuesta entre sus fragmentos. Con un margen de 0,001 rescatan también vo-014: es ajustar el corte a una pregunta conocida. En el segundo grupo no rescatan ninguna.
* Como no cambia ninguna respuesta, no hace falta la evaluación de punta a punta. Los issues que dependían de cambiar el umbral (#85 y #86) se cierran como no planeados.

## Consecuencias

* Positivas: el umbral sigue simple y sin un vector más por consulta. El set queda con las 12 preguntas sin respuesta con palabras del glosario, así que la CI avisa si una entrada nueva del glosario empieza a hacerlas pasar.
* Negativas / costos aceptados: 9 de las 17 preguntas de vocabulario y 8 de las 15 del segundo grupo siguen en "no encontré".
* Riesgos: el set es chico, y una pregunta nueva puede cambiar la comparación. Mitigación: la medición se repite con el mismo método si el glosario crece o el set suma preguntas.

## Supuestos y datos faltantes

* El cuello de botella no es el umbral, sino la búsqueda: casi la mitad de las preguntas de vocabulario que quedan debajo no tienen la respuesta entre los 5 primeros. Mejorar eso pide más vocabulario o una búsqueda que lo entienda, no un corte más bajo.
* Sumar al glosario las palabras de vo-* o vu-* las haría pasar, pero sería ajustar a las respuestas conocidas (ADR-0020). Una entrada nueva tiene que salir del set regular o de la norma.
* No se probó un corte distinto por cada entrada del glosario: con 12 preguntas sin respuesta repartidas en 6 entradas, sería ajustar a cada pregunta.
