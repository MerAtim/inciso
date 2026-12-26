# ADR-0005: Respuestas con citas verificables y evaluación automática

* **Estado:** Propuesto
* **Fecha:** 2026-12-25

## Contexto

Un asistente que responde sobre impuestos puede causar daño si inventa: una respuesta segura y equivocada lleva a emitir mal un comprobante. Los modelos de lenguaje inventan con naturalidad cuando no tienen el dato. Además, sin una medición, no se puede saber si un cambio (otro modelo, otro tamaño de fragmento) mejora o empeora las respuestas.

## Opciones consideradas

### Opción A: respuestas libres, revisadas a ojo
* Pros: rápido de construir.
* Contras: no hay forma de verificar una respuesta ni de detectar que un cambio la empeoró.

### Opción B: respuestas con citas obligatorias y evaluación automática
* Pros: cada afirmación se puede verificar contra el texto oficial; un set de preguntas con su respuesta esperada mide la calidad en cada cambio.
* Contras: armar y mantener el set de evaluación lleva trabajo.

## Decisión

Opción B, con estas reglas:

* **Cada respuesta cita** los fragmentos que la sustentan (norma, artículo, inciso) con un enlace a la fuente oficial. Una respuesta sin citas no se muestra.
* **Si la búsqueda no encuentra un fragmento suficientemente relevante, Inciso dice que no encontró la respuesta** en vez de redactar una. Es preferible un "no sé" a una respuesta inventada.
* **Las citas se verifican en código:** el texto citado tiene que existir en los fragmentos recuperados. El modelo no puede citar algo que no se le dio.
* **Set de evaluación versionado:** preguntas reales con la norma y el artículo que las responden. Mide dos cosas por separado: si la búsqueda trae el fragmento correcto (recuperación) y si la respuesta se sostiene en lo citado (fidelidad).
* **En la CI** corre la evaluación de la recuperación con vectores precalculados; si baja de un mínimo, la CI falla. La de punta a punta corre en local con el modelo real (ADR-0002).
* Cada respuesta aclara que es orientativa y no reemplaza el consejo de un contador.

## Consecuencias

* Positivas: respuestas verificables; los cambios se deciden con números, no a ojo.
* Negativas / costos aceptados: más respuestas de "no encontré" que con un asistente libre.
* Riesgos: un set de evaluación chico o sesgado da números engañosos. Mitigación: empezar con preguntas variadas (fáciles, difíciles y sin respuesta en el corpus) y sumar cada error encontrado como pregunta nueva.

## Supuestos y datos faltantes

* El umbral de relevancia y el mínimo de la CI se fijan con las primeras mediciones de la fase 2. El mínimo de la CI quedó fijado en el sprint 4: acierto @5 de 80% y MRR de 0,70 en las preguntas con respuesta, con la búsqueda híbrida (ADR-0009). Lo mide `inciso.check_retrieval` con el fixture `backend/evaluation/fixture.json`.
* Falta confirmar las condiciones de reutilización de los textos de la fuente oficial antes de publicar el corpus o una demo.
