# ADR-0002: Modelos de IA locales con Ollama, detrás de puertos

* **Estado:** Aceptado
* **Fecha:** 2026-12-25

## Contexto

Inciso necesita dos modelos: uno de embeddings (convierte un texto en un vector para buscar por significado) y uno de lenguaje (redacta la respuesta a partir de los fragmentos encontrados). El proyecto es personal y sin presupuesto. Las preguntas pueden incluir datos de quien consulta (su actividad, sus montos), y la normativa está en español.

La máquina de desarrollo tiene 64 GB de RAM y una GPU de 4 GB: los modelos corren sobre todo en el procesador.

## Opciones consideradas

### Opción A: API de un proveedor (Claude, por ejemplo)
* Pros: la mejor calidad de respuesta; nada que instalar.
* Contras: costo por consulta; las preguntas salen de la máquina; una demo pública necesita un tope de gasto.

### Opción B: modelos locales con Ollama
* Pros: sin costo; nada sale de la máquina; funciona sin conexión.
* Contras: menor calidad que un modelo grande de un proveedor; más lento en CPU; una demo pública necesitaría un servidor con recursos.

### Opción C: empezar solo con un modelo falso
* Pros: permite construir la búsqueda sin decidir el modelo.
* Contras: no se puede medir la calidad real de las respuestas.

## Decisión

Opción B, con el modelo detrás de dos puertos de `application`:

* `EmbeddingModel`: texto a vector.
* `LanguageModel`: instrucciones y contexto a texto.

Los adaptadores de Ollama viven en `infrastructure` y hablan con su API HTTP local. Los tests usan implementaciones falsas y deterministas. Usar un proveedor pago más adelante es sumar un adaptador, sin tocar el dominio ni los casos de uso.

Los nombres de los modelos se configuran por variables de entorno (`INCISO_EMBEDDING_MODEL`, `INCISO_LANGUAGE_MODEL`), no en el código.

## Consecuencias

* Positivas: costo cero; privacidad por diseño; el cambio de modelo queda aislado.
* Negativas / costos aceptados: respuestas más lentas y de menor calidad que con un modelo grande. La evaluación (ADR-0005) dice cuánto.
* Riesgos: la CI no puede correr un modelo de varios GB en cada cambio. Mitigación: en la CI corren los tests con modelos falsos y la evaluación de la búsqueda con vectores ya calculados; la evaluación de punta a punta con el modelo real corre en local y su resultado se registra.

## Supuestos y datos faltantes

* Los modelos concretos se eligen en la fase 2, midiendo con el set de evaluación: un modelo de embeddings multilingüe (candidato: bge-m3) y un modelo de lenguaje de unos 8 mil millones de parámetros que entre en la RAM con margen. Se registra la elección y la medición en un ADR propio.
* Cambiar el modelo de embeddings obliga a recalcular todos los vectores: cada vector guarda con qué modelo se calculó.

## Referencias

* Ollama, documentación de la API HTTP.
