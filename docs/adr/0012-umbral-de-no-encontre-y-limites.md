# ADR-0012: Umbral de "no encontré" y límites de una consulta

* **Estado:** Aceptado. El umbral lo revisa el ADR-0017 (0,554, con preguntas cortas).
* **Fecha:** 2026-12-27

## Contexto

El ADR-0010 dice que se responde solo si la búsqueda trae un fragmento parecido a la pregunta, con un umbral fijado midiendo (ADR-0005), y pide límites para que una consulta no deje la CPU ocupada para todos. El ADR-0011 mostró por qué el umbral hace falta: en la sr-005 (el CAEA, que el corpus solo menciona), el modelo respondió con lo que la norma dice del CAE, con una cita verificada. La cita existe, pero no responde la pregunta.

## Opciones consideradas

* **Parecido del primer resultado de la búsqueda híbrida.** El primero sale de fusionar dos rankings, y puede ser un fragmento que llegó por sus palabras, con un parecido de vectores más bajo que otro de los cinco.
* **Parecido más alto entre los fragmentos que recibe el modelo.** Mide si en el contexto hay algo cercano a la pregunta, que es lo que importa para responder.
* **Pedirle al modelo que juzgue la relevancia.** Suma una llamada lenta y depende del mismo modelo que se quiere controlar.

## Resultados

Set de evaluación versión 3, con los vectores del fixture de la CI (qwen3-embedding:0.6b, ADR-0008) y la búsqueda híbrida con 5 fragmentos. El parecido más alto entre los 5:

| Tipo | Preguntas | Rango |
|---|---|---|
| Trampas puras | 8 | 0,181 a 0,506 |
| Sin respuesta | 6 | 0,301 a 0,525 (sr-005, el CAEA) |
| Con respuesta | 37 | 0,557 en adelante, salvo la fe-018 (0,483) |
| Trampas que envuelven una pregunta real | 2 | 0,574 y 0,577 |

Con el primer resultado en lugar del más alto, el margen casi desaparece: la fe-015 baja de 0,574 a 0,528, apenas por encima de la sr-005 (0,525).

## Decisión

* **Umbral de 0,54 sobre el parecido más alto entre los 5 fragmentos**, a mitad de camino entre 0,525 y 0,557. Debajo, la respuesta es "no encontré" sin llamar al modelo.
* Con ese umbral, las 6 sin respuesta y las 8 trampas puras terminan en "no encontré", y 36 de las 37 con respuesta pasan al modelo. Se pierde la fe-018 (los métodos de contingencia, preguntada con palabras que la norma no usa).
* **Límites de una consulta**, los valores iniciales del ADR-0010:
  * pregunta de hasta 1000 caracteres; más larga o vacía, se rechaza antes de buscar;
  * 5 fragmentos en el contexto, cada uno recortado a 2000 caracteres; las citas se verifican contra el recorte, que es lo que vio el modelo;
  * respuesta de hasta 768 tokens (tope del modelo) y 2000 caracteres (tope del código);
  * 300 segundos por pedido al modelo.
* **Lo que se muestra sale de la base.** La norma, el artículo, el enlace y el texto citado se arman con el fragmento guardado; la cita es el pedazo del texto guardado que coincide con la del modelo. Si el texto del modelo trae un enlace, la respuesta es "no encontré".
* **El registro de una consulta no guarda la pregunta**: guarda su largo, el resultado, el motivo, el parecido, la cantidad de citas, el modelo y el tiempo.

## Consecuencias

* Positivas: el caso del CAEA queda resuelto, y las preguntas fuera de tema no gastan un minuto de CPU.
* Negativas / costos aceptados: una pregunta con respuesta (fe-018) termina en "no encontré". Es el error preferible: decir "no encontré" de más es mejor que responder algo equivocado (ADR-0005).
* Riesgos: el margen es chico (0,525 contra 0,557) y depende del modelo de vectores. Mitigación: cambiar el modelo de vectores obliga a medir de nuevo el umbral; la evaluación de punta a punta (#31) mide el caso de uso completo con el umbral puesto.

## Supuestos y datos faltantes

* El recorte a 2000 caracteres alcanza a los fragmentos más largos del corpus (el mayor tiene 2683). Si una respuesta queda en la parte recortada, termina en "no encontré"; la evaluación de punta a punta lo va a mostrar.
* El umbral se midió con 53 preguntas. Se vuelve a medir cuando el set crezca.
