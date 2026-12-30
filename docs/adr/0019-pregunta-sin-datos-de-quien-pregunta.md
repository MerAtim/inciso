# ADR-0019: Buscar con la pregunta sin los datos de quien pregunta

* **Estado:** Aceptado
* **Fecha:** 2026-12-29

## Contexto

Cuando la pregunta empieza con una presentación, la búsqueda empeora. "Soy Juana Pérez, ¿puedo hacer facturas desde el celular?" (fe-039) tiene 0,515 de parecido, y la misma pregunta sin el nombre (fe-002) tiene 0,627. Con el umbral de 0,554 (ADR-0017) termina en "no encontré", aunque el artículo 7° de la RG 4291 la responde. El reordenador no lo arregla (ADR-0018).

Un nombre o un CUIT no están en ninguna norma: solo alejan la pregunta de la que la responde. Y son datos personales que no hace falta usar para buscar (LLM02, ADR-0010).

Lo difícil es no borrar lo que cambia la respuesta. "Soy monotributista" o "soy responsable inscripto" también son datos de quien pregunta, pero deciden qué factura corresponde.

## Opciones consideradas

* **Reglas fijas** para los comienzos más comunes: saludos, "soy", "me llamo" o "mi nombre es" seguidos de un nombre con mayúscula, y los números de CUIT, CUIL o DNI. Son rápidas y predecibles, pero solo sacan lo que prevén.
* **Una llamada al modelo de lenguaje** (gemma4:e4b) que reescriba la pregunta sin esos datos. Es más flexible, pero suma una llamada por consulta. Además, el servidor MCP pasaría a depender del modelo de lenguaje, cuando hoy busca sin él y en menos de un segundo (ADR-0014).
* **No hacer nada**, y aceptar que una presentación puede terminar en "no encontré".

## Resultados

El set pasa a la versión 5. Suma variantes de preguntas que ya estaban: con saludo, nombre, CUIT o CUIL (fe-042 a fe-046, sr-012 y sr-013), y con un saludo delante de la situación fiscal, que tiene que quedar (fe-047 y fe-048). El parecido más alto entre los 5 primeros fragmentos, con los modelos reales:

| Pregunta | Agrega | Como viene | Limpia | La original |
|---|---|---|---|---|
| fe-039 | nombre | 0,515 | 0,627 | 0,627 (fe-002) |
| fe-044 | nombre | 0,430 | 0,569 | 0,569 (fe-006) |
| fe-043 | saludo, nombre y CUIT | 0,587 | 0,626 | 0,626 (fe-007) |
| fe-046 | saludo | 0,616 | 0,627 | 0,627 (fe-002) |
| fe-042 | saludo y nombre | 0,609 | 0,583 | 0,583 (fe-003) |
| fe-045 | saludo, nombre y CUIL | 0,619 | 0,605 | 0,605 (fe-011) |
| fe-047 | saludo | 0,615 | 0,557 | 0,570 (fe-020) |
| fe-048 | saludo | 0,593 | 0,557 | 0,557 (fe-021) |
| sr-012 | saludo y nombre | 0,520 | 0,551 | 0,551 (sr-007) |
| sr-013 | nombre y CUIT | 0,422 | 0,431 | 0,431 (sr-009) |

* **Limpia, cada variante vuelve al parecido de su original**, que es el que ya está medido. La excepción es fe-047, que queda con un punto donde la original tiene una coma. Las preguntas con respuesta debajo del umbral bajan de 4 a 2: se recuperan fe-039 y fe-044, y quedan fe-018 y fe-038, que no tienen presentación. Ninguna sin respuesta pasa el umbral.
* **Un nombre baja el parecido mucho** (0,11 y 0,14 en fe-039 y fe-044). Un saludo lo mueve poco, para un lado o para el otro: es el ruido del modelo de vectores.
* **La mayúscula importa.** Sin el saludo, lo que queda empieza en minúscula ("soy responsable inscripto..."). Así, fe-048 daba 0,529 y fe-047, 0,536: las dos quedaban debajo del umbral. Con la primera letra en mayúscula dan 0,557.
* **gemma4:e4b reescribiendo** tardó unos 3 segundos por pregunta (17 la primera, al cargar el modelo). Además, en fe-020 y fe-047 borró "Soy monotributista", aunque la instrucción pedía dejarlo. Las reglas no lo tocan.

## Decisión

* **Reglas fijas**, en `inciso.normativa.domain.query.search_text`. Sacan:
  * los saludos del principio ("Hola", "Buen día", "¿Cómo va?");
  * la presentación del principio, "soy", "me llamo" o "mi nombre es", seguida de un nombre de hasta cuatro palabras con mayúscula, que termina en un signo, en "y" o en el final;
  * los números de CUIT o CUIL con guiones en cualquier parte, y los de CUIT, CUIL o DNI que vienen con su nombre adelante.
* **No se saca** "soy" seguido de una palabra en minúscula ("soy monotributista") ni de una situación fiscal aunque venga con mayúscula ("Soy Responsable Inscripto"). Tampoco un número sin su nombre adelante, porque puede ser un monto o un artículo.
* Lo que queda empieza con mayúscula. Si no queda nada, se busca con la pregunta como vino.
* **Se aplica en la búsqueda** (`SearchNormativa`), al vector y a la búsqueda por palabras. Así lo usan el endpoint, el servidor MCP y la CI. El modelo de lenguaje sigue recibiendo la pregunta entera: puede necesitar el contexto, y corre local.
* El fixture guarda el vector de la pregunta limpia. Las variantes que quedan iguales a su original comparten el vector.

## Consecuencias

* Positivas: una presentación ya no lleva a "no encontré". El nombre y el CUIT no llegan al modelo de vectores ni a la consulta de la base. La búsqueda sigue en menos de un segundo y sin el modelo de lenguaje.
* Negativas / costos aceptados: las reglas no sacan lo que no prevén, como un nombre en minúscula, uno sin "soy" delante, un correo o un teléfono. Con esos, la búsqueda queda como antes de este cambio. La lista de situaciones fiscales que se quedan es fija.
* Riesgos: borrar algo que cambia la respuesta. Mitigación: tests con lo que no se tiene que tocar (situaciones fiscales con y sin mayúscula, "soy de Rosario", montos, artículos, "¿Cómo va el pedido del CAE?"), y las variantes fe-047 y fe-048 en el set.

## Supuestos y datos faltantes

* El margen del umbral no cambia: sr-012, limpia, es la sr-007 (0,551). La diferencia es que una presentación ya no la mueve.
* Las variantes se escribieron para este cambio, y las reglas se ajustaron a ellas: los casos reales que aparezcan usando la aplicación se suman al set.
