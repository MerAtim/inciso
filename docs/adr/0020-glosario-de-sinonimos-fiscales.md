# ADR-0020: Glosario de sinónimos fiscales

* **Estado:** Aceptado. Revisado en el #77: el glosario quedó con 6 entradas (ver al final).
* **Fecha:** 2026-12-29

## Contexto

La gente no pregunta con las palabras de la norma. Dice "monotributista" donde la norma dice "Régimen Simplificado para Pequeños Contribuyentes", "celular" donde dice "dispositivos móviles", "cliente" donde dice "adquirente". Es el problema que dejaron abierto el ADR-0009 y la evaluación de punta a punta: dos de las cuatro respuestas que citaban bien y concluían mal (fe-014 y fe-020) no recibían el artículo correcto entre sus fragmentos.

Un glosario traduce esas palabras a las de la norma antes de buscar. Para medirlo sin hacerse trampa, el set versión 6 tiene un grupo de validación (#74): 17 preguntas de vocabulario escritas antes de armar el glosario. Con la búsqueda de hoy, ese grupo acierta 53% @5, con 0,33 de MRR, y 9 de las 17 quedan debajo del umbral de "no encontré".

## Opciones consideradas

* **Sumar los términos de la norma a la búsqueda por palabras (BM25).** El vector de la pregunta no cambia, así que el parecido y el umbral tampoco.
* **Sumarlos al texto con que se calcula el vector de la pregunta.**
* **Sumarlos a las dos.**
* **No sumar glosario.**

## Cómo se armó

Cada entrada tiene palabras de la calle, los términos de la norma que les corresponden y de dónde sale. Se verificó que cada término de la norma está en el corpus.

* **Glosario estricto**, 7 entradas, todas sacadas de las preguntas de siempre (directas y parafraseadas). Por ejemplo: "monotributista" se traduce a "Régimen Simplificado, pequeños contribuyentes" (fe-014, fe-020); "celular" o "app", a "dispositivos móviles, Facturador Móvil" (fe-002, fe-041); "cliente", a "adquirente, comprador, receptor" (fe-008); "se cayó" o "no anda", a "inoperatividad, inconvenientes" (fe-011). Las otras son "negocio" (fe-026), "se rompió" (fe-017) y "dólares" (fe-036).
* **Glosario completo**: el estricto más tres entradas sacadas de la norma: "factura" por "comprobante", "AFIP" o "ARCA" por "Administración Federal", y "ticket" por "tique". "ARCA" y "ticket" también aparecen en preguntas de validación. Por eso se midieron los dos glosarios: si el completo ganara solo por esas entradas, la mejora no valdría.

Una limitación: la misma persona escribió el grupo de validación y el glosario. Las entradas salen de las preguntas de siempre y de la norma, pero no hay una separación total entre las dos cosas.

## Resultados

Mismo método que la CI, con el set versión 6 y los modelos reales. Acierto @5 y MRR por grupo:

| Opción | Directas | Parafraseadas | Vocabulario (validación) | Vocabulario debajo del umbral |
|---|---|---|---|---|
| Sin glosario | 91%, 0,75 | 77%, 0,71 | 53%, 0,33 | 9 de 17 |
| Estricto, en palabras | 91%, 0,75 | 96%, 0,81 | 59%, 0,44 | 9 de 17 |
| Completo, en palabras | 91%, 0,75 | 96%, 0,81 | 59%, 0,44 | 9 de 17 |
| Estricto, en el vector | 91%, 0,75 | 88%, 0,69 | 47%, 0,33 | 8 de 17 |
| Completo, en el vector | 86%, 0,69 | 88%, 0,73 | 47%, 0,33 | 6 de 17 |
| Estricto, en los dos | 91%, 0,75 | 96%, 0,68 | 59%, 0,41 | 9 de 17 |
| Completo, en los dos | 86%, 0,69 | 96%, 0,74 | 59%, 0,45 | 6 de 17 |

En ninguna opción una pregunta sin respuesta pasa el umbral: la más alta sigue en 0,551.

* **En las palabras, el glosario mejora el grupo de validación**, y el estricto da exactamente lo mismo que el completo. Las entradas que comparten palabras con la validación no explican la mejora. Cuatro preguntas de vocabulario suben y ninguna baja: vo-005 y vo-016 (monotributista) pasan al primer puesto, vo-001 ("la app del teléfono", "no anda") entra en el puesto 3, y vo-008 ("cliente") en el 8.
* **En las parafraseadas la mejora es grande, pero no sirve como prueba**: el glosario salió de esas preguntas. fe-011 y fe-045 pasan de no aparecer al primer puesto, y fe-014, fe-020 y fe-047 suben al segundo. fe-026 y fe-040 bajan del primero al segundo.
* **En el vector, el glosario empeora el orden.** Las directas bajan con el completo, y el vocabulario baja a 47% @5. Sube el parecido de algunas preguntas de vocabulario y las acerca al umbral, pero también podría subir el de una sin respuesta: con un set chico es una apuesta.
* **Ninguna opción saca al vocabulario de abajo del umbral sin tocar el vector.** Las 9 preguntas siguen terminando en "no encontré" aunque su artículo suba en el orden: el umbral mira el parecido de vectores, y el glosario en las palabras no lo mueve.

## Decisión

* **Se suma el glosario estricto, solo en la búsqueda por palabras.** Se aplica después de sacar los datos de quien pregunta (ADR-0019) y no cambia el vector ni el umbral.
* Cada entrada sale de una pregunta de siempre o de la norma, nunca de una de validación, y lleva anotado de dónde sale. Se descartan "factura", "AFIP/ARCA" y "ticket": no mejoran nada, y "factura" se expandiría en casi todas las preguntas.
* **Las preguntas de vocabulario siguen fuera del mínimo de la CI.** Con 59% @5 quedan lejos del 80%, y se informan aparte para ver si una entrada nueva las mejora o las empeora.
* El glosario se implementa en el #76 y se cierra con la evaluación de punta a punta en el #77.

## Consecuencias

* Positivas: el grupo de validación mejora de 0,33 a 0,44 de MRR, sin costo de tiempo, sin un modelo más y sin tocar el umbral. Las dos preguntas de "monotributista" que concluían mal ahora reciben el artículo correcto más arriba.
* Negativas / costos aceptados: la mejora fuera de muestra es chica: 4 de 17 preguntas suben, y el acierto @5 pasa de 9 a 10. Las 9 preguntas de vocabulario debajo del umbral siguen en "no encontré". El glosario es una lista fija que hay que mantener a mano.
* Riesgos: una entrada mal elegida puede traer artículos que no responden. Mitigación: cada entrada se mide con el grupo de validación antes de sumarse, y un test verifica que sus términos están en el corpus.

## Revisión con la evaluación de punta a punta (#77)

La evaluación de punta a punta mostró que dos entradas empeoraban respuestas que antes salían bien, aunque en la búsqueda casi no se notaba:

* **"cliente" traducía también a "receptor"**, la palabra que usa la RG 4367 de factura de crédito MiPyME. Para fe-008 ("¿Qué datos tiene que tener la factura electrónica que le mando al cliente?"), 4 de los 5 fragmentos pasaron a ser de esa norma, y el modelo respondió sobre el vencimiento de la factura de crédito. Sin "receptor", fe-008 vuelve a responderse bien. En la búsqueda, el MRR del vocabulario baja de 0,44 a 0,43.
* **"negocio", "local" y "comercio"** no mejoraban ninguna pregunta de vocabulario, y bajaban a fe-026, la pregunta de la que salieron, del primer al segundo puesto. Con ese orden, el modelo citó un texto que no estaba en los fragmentos. Sin la entrada, fe-026 se responde bien y el MRR de las parafraseadas sube de 0,81 a 0,83.

El glosario queda con 6 entradas. La lección para las próximas entradas: medir la búsqueda no alcanza. Una entrada también se prueba con la evaluación de punta a punta de las preguntas que expande.


* Con 17 preguntas de validación, una pregunta mueve el acierto casi 6 puntos: la diferencia entre 53% y 59% es una pregunta.
* El problema de fondo del vocabulario es el umbral: el parecido de vectores de una pregunta con palabras de la calle es bajo aunque la norma la responda. Sumar el glosario al vector sería el camino para eso, pero hoy empeora el orden, y no se probó con un set más grande.
