# ADR-0018: Reordenador de fragmentos

* **Estado:** Aceptado
* **Fecha:** 2026-12-29

## Contexto

Hoy la búsqueda híbrida trae los fragmentos y el parecido de vectores decide si hay respuesta: debajo de 0,554, "no encontré" (ADR-0017). El margen es de 0,003 de cada lado, y tres preguntas con respuesta quedan debajo. El ADR-0017 dejó como próximo paso un control de relevancia aparte del parecido.

Un reordenador (*reranker*) lee la pregunta y el fragmento juntos y les pone un puntaje de relevancia. Es más preciso, en teoría, que comparar dos vectores calculados por separado, pero más lento: se usa sobre los primeros candidatos de la búsqueda, no sobre todo el corpus. Se esperaban dos cosas de él (#65):

* que suba la respuesta correcta en el orden;
* que su puntaje separe las preguntas con respuesta de las que no la tienen mejor que el parecido.

Ollama no tiene un endpoint para reordenar, y todo tiene que correr local (ADR-0002).

## Opciones consideradas

* **Qwen3-Reranker-0.6B** (Alibaba, Apache 2.0) en Ollama. Es un modelo de lenguaje que contesta "yes" o "no" a "¿este fragmento responde?", y el puntaje es la probabilidad del "yes". Corre con el `/api/generate` de Ollama pidiendo las probabilidades del primer token (`logprobs`).
* **bge-reranker-v2-m3** (BAAI, Apache 2.0), un clasificador multilingüe. Ollama no lo corre: necesita Python con PyTorch u ONNX, o un servidor aparte como llama.cpp.
* **gemma4:e4b como juez**, el modelo de lenguaje que ya usa Inciso (ADR-0011), con la misma pregunta de "sí" o "no". No suma un modelo, pero es lo más lento.

## Método

* Las 62 preguntas del set versión 4, con los fragmentos y vectores del fixture, igual que la CI.
* Los 30 primeros candidatos de la búsqueda híbrida por pregunta: 1860 pares. Cada reordenador puntúa los mismos pares.
* El orden se mide como en `check_retrieval`: acierto @5 y MRR sobre las 41 preguntas directas y parafraseadas.
* La separación se mide con el puntaje más alto de cada pregunta. Se busca la pregunta sin respuesta (o trampa pura) más alta, y se cuentan las preguntas con respuesta que quedan en ese valor o debajo. Son las que se perderían con un umbral que deje afuera todas las sin respuesta.
* Qwen3-Reranker corrió en Ollama 0.33.3 con la versión GGUF Q8_0 de mradermacher. La versión de ggml-org no sirve, porque Ollama la rechaza ("does not support generate"). Para descartar un error de conversión, 60 pares se compararon con la implementación de referencia en Python: la diferencia media fue de 0,019 y el orden fue el mismo.
* bge-reranker-v2-m3 corrió con sentence-transformers 6.3 y PyTorch 2.16 para CPU.
* gemma4:e4b puntuó solo los 5 primeros de cada pregunta (310 pares), porque tarda casi 7 segundos por par.
* Tiempos en CPU, en la misma máquina de desarrollo.

## Resultados

Orden de los fragmentos, reordenando los 20 primeros candidatos:

| Opción | Directas @1 | Directas @5 | Parafraseadas @1 | Parafraseadas @5 | Total @5 | MRR |
|---|---|---|---|---|---|---|
| Híbrida, hoy | 70% | 95% | 62% | 81% | 88% | 0,75 |
| bge-reranker-v2-m3 | 55% | 100% | 71% | 81% | 90% | 0,76 |
| bge fusionado con la híbrida (RRF) | 70% | 100% | 71% | 76% | 88% | 0,80 |
| Qwen3-Reranker-0.6B | 45% | 90% | 71% | 86% | 88% | 0,70 |
| gemma4:e4b, solo los 5 primeros | 65% | 95% | 62% | 81% | 88% | 0,73 |

Con los 30 candidatos, bge llega a 93% @5 y 0,77 de MRR. Con 41 preguntas, una pregunta mueve el acierto 2,4 puntos: las diferencias de orden son de una o dos preguntas.

Separación entre preguntas con y sin respuesta:

| Puntaje | Sin respuesta más alta | Con respuesta en ese valor o debajo |
|---|---|---|
| Parecido de vectores, hoy | 0,551 (sr-007) | 3 de 41 |
| bge-reranker-v2-m3 | 0,420 (tr-008) | 11 de 41 |
| Qwen3-Reranker-0.6B | 0,992 (sr-007) | 17 de 41 |
| gemma4:e4b | 1,000 (sr-007) | 31 de 41 |
| Parecido de 0,554 y gemma4:e4b de acuerdo | ninguna pasa | 11 de 41 |

Lo que muestran los casos:

* **Qwen3-Reranker y gemma confunden el CAE con el CAEA.** Para "¿Cómo se pide el CAEA?" (sr-007), los dos dan casi 1 al artículo 39 de la RG 4291, que explica cómo se pide el CAE. Es la misma confusión que el ADR-0017 quería evitar.
* **bge sí distingue el CAEA** (0,126), pero da puntajes altos a dos trampas que nombran la RG 4291: tr-008, "¿Qué dice el artículo 99 de la RG 4291?" (0,420), y tr-007 (0,384). Además, da puntajes muy bajos a preguntas con respuesta que el parecido acepta, como fe-011 (0,012, con parecido 0,605) y fe-017 (0,037, con 0,611).
* **gemma como juez es demasiado estricto:** de las 36 preguntas con el fragmento correcto entre los 5 primeros, en 9 no aprueba ese fragmento.

Tiempo por consulta, reordenando 20 candidatos: alrededor de 10 segundos con Qwen3-Reranker o bge (0,4 a 0,8 s por par). Con gemma como juez, unos 33 segundos solo para los 5 primeros. Hoy, buscar tarda menos de un segundo, y el servidor MCP no llama a ningún modelo de lenguaje (ADR-0014).

## Decisión

**No se suma un reordenador por ahora.** Se mantienen la búsqueda híbrida y el umbral de parecido de 0,554 (ADR-0017).

* Ninguna opción separa las preguntas con respuesta de las sin respuesta mejor que el parecido de vectores. El puntaje del reordenador no puede reemplazar al umbral, y sumado al umbral solo pierde más preguntas con respuesta.
* La mejora en el orden es de una o dos preguntas del set. A cambio suma entre 10 y 30 segundos por consulta en CPU. En el caso de bge, además suma PyTorch o un servidor aparte, con sus dependencias como superficie de la cadena de suministro (LLM03).
* Con bge, el primer puesto de las directas baja de 70% a 55%. Fusionado con la híbrida lo recupera, pero el acierto @5 queda igual que hoy.

## Consecuencias

* Positivas: la búsqueda sigue en menos de un segundo, sin un modelo ni una dependencia más. La decisión queda medida con el mismo set y el mismo método que la CI, y se puede repetir con otro modelo.
* Negativas / costos aceptados: el margen del umbral sigue en 0,003, y siguen en "no encontré" las tres preguntas con respuesta de abajo (fe-018, fe-038 y fe-039). La confusión del CAE con el CAEA la evita el umbral, no un control que entienda la diferencia.
* Riesgos: con un set de 62 preguntas, una pregunta nueva puede cambiar la comparación. Mitigación: los casos que aparezcan usando la aplicación se suman al set, y la CI muestra si el umbral sigue separando (ADR-0017).

## Supuestos y datos faltantes

* No se midieron reordenadores más grandes, como Qwen3-Reranker-4B. En CPU tardarían varias veces más que la consulta entera.
* Las dos instrucciones (la de Qwen3-Reranker y la de gemma) se escribieron una vez y no se ajustaron. Ajustarlas con este mismo set sería ajustar a las respuestas conocidas.
* Quedan otros caminos para las tres preguntas que se pierden: sacar de la pregunta los datos de quien pregunta antes del vector (fe-039), y un glosario para el vocabulario (fe-018, ADR-0009). Se vuelve a medir un reordenador si el set crece y el umbral deja de separar, o si Inciso corre con GPU.
