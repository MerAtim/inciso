# ADR-0009: Búsqueda híbrida

* **Estado:** Aceptado
* **Fecha:** 2026-12-26

## Contexto

Con solo vectores (ADR-0008), la búsqueda falla en algunas preguntas que usan una palabra distinta a la de la norma o que nombran algo literal, como un código de comprobante. La idea de una búsqueda híbrida es sumar una segunda búsqueda por palabras y combinar las dos listas. Tiene que excluir las disposiciones derogadas y correr en PostgreSQL (ADR-0003), sin servicios extra.

La medición usa el set de evaluación (versión 2, 37 preguntas con respuesta y 6 sin respuesta) contra la base, con el comando `inciso.evaluate_search` y qwen3-embedding:0.6b.

## Opciones consideradas

**Cómo combinar las dos listas.** El parecido de los vectores va de -1 a 1 y el puntaje por palabras no tiene techo: no se pueden sumar. RRF (Reciprocal Rank Fusion) usa solo los puestos: cada lista le da a cada fragmento 1 / (60 + puesto). Lo que sale arriba en las dos queda primero. Es el método más usado y no tiene nada que ajustar contra el set.

**Cómo puntuar por palabras.**

* **ts_rank**, el que trae PostgreSQL. Cuenta cuántas veces aparecen las palabras de la pregunta, pero no sabe cuáles son raras.
* **BM25**, la fórmula clásica de los buscadores. Les da más peso a las palabras que aparecen en pocos fragmentos y castiga a los fragmentos largos. PostgreSQL no lo trae; las extensiones que lo agregan suman una dependencia. Con las estadísticas de `ts_stat`, se calcula en una consulta SQL.

## Resultados

Sobre las 37 preguntas con respuesta:

| Búsqueda | Acierto @1 | Acierto @5 | MRR |
|---|---|---|---|
| Solo vectores | 68% (25) | 86% (32) | 0.76 |
| Solo palabras, BM25 | 27% (10) | 70% (26) | 0.45 |
| Híbrida con ts_rank | 49% (18) | 76% (28) | 0.61 |
| Híbrida con BM25 | 68% (25) | 86% (32) | 0.75 |

* **Con ts_rank, la híbrida empeora.** "Factura" está en casi todo el corpus y pesa lo mismo que una palabra rara: la lista por palabras es casi ruido y desplaza respuestas que los vectores tenían primeras.
* **Con BM25, la híbrida empata con solo vectores.** Mejora 8 preguntas y empeora 6. Gana cuando la pregunta usa las palabras de la norma ("código de comprobante de la Factura B", "presupuesto o remito"). Pierde en preguntas coloquiales ("se me rompió el controlador fiscal"), donde la lista por palabras trae artículos que comparten palabras comunes.
* **"Monotributista" sigue sin resolverse.** La norma dice "Régimen Simplificado" y ninguna de las dos búsquedas conecta esas palabras.
* **Decir "no encontré" no cambia.** En los dos casos, 36 de 37 preguntas con respuesta superan el parecido más alto de una pregunta sin respuesta (0,525). Para eso se usa el parecido de vectores del primer resultado, que es comparable entre preguntas; el puntaje de RRF no lo es.
* **Los derogados ya no aparecen.** Con solo vectores, el acierto @5 subió de 84% (ADR-0008, en memoria y con derogados) a 86%.

## Decisión

La búsqueda por defecto es **híbrida, con RRF y BM25**, sobre los fragmentos vigentes. Cada lista trae 50 candidatos antes de fusionar.

En el set empata con solo vectores, y el desempate es por lo que el set casi no mide: quien consulta normativa fiscal escribe números de resolución, códigos y nombres literales, y ahí los vectores son débiles. Los tres modos quedan disponibles en `SearchNormativa` y en el comando, para volver a medir cuando crezca el set o el corpus.

## Consecuencias

* BM25 recorre todos los fragmentos vigentes en cada consulta. Con unos cientos tarda milisegundos; con decenas de miles habrá que filtrar antes con el índice GIN o pasar a una extensión.
* Igual que el ADR-0008, la decisión se toma con 37 preguntas: una pregunta mueve casi 3 puntos. Por eso no se ajustan pesos de la fusión contra el set, que se aprendería las preguntas en vez de mejorar la búsqueda.
* El mínimo de la CI (sprint 4) se fija sobre la búsqueda híbrida.
* Para el vocabulario quedan dos caminos, a medir: un glosario chico de sinónimos fiscales ("monotributista" por "Régimen Simplificado") o un modelo que reordene los primeros resultados.
