# ADR-0001: Monolito modular con FastAPI y Clean Architecture

* **Estado:** Aceptado
* **Fecha:** 2026-12-25

## Contexto

Inciso responde preguntas sobre la normativa de facturación electrónica argentina citando el texto de donde sale cada respuesta. El trabajo se parte en cuatro responsabilidades: incorporar la normativa (descargarla, partirla en fragmentos e indexarla), buscar los fragmentos que responden una pregunta, redactar la respuesta con sus citas y medir la calidad de todo eso. Hay una sola desarrolladora, sin tráfico real, y el proyecto va a ser auditado.

## Opciones consideradas

### Opción A: monolito modular en FastAPI, capas por módulo
* Pros: un solo despliegue; los límites entre módulos se verifican con import-linter; OpenAPI automático; Python es el ecosistema natural de las herramientas de IA.
* Contras: más código propio que con un framework que trae todo armado.

### Opción B: un framework de orquestación de LLM como base (LangChain, LlamaIndex)
* Pros: cargadores, divisores de texto y cadenas de RAG listos para usar.
* Contras: el dominio queda acoplado a las abstracciones del framework, que cambian seguido; es difícil explicar y testear lo que pasa adentro. Para un proyecto que se audita, la caja negra resta.

### Opción C: servicios separados (ingesta, búsqueda, respuestas)
* Pros: escalan por separado.
* Contras: complejidad distribuida sin un problema que la justifique.

## Decisión

Opción A. Módulos previstos: `normativa` (ingesta y fragmentos), `busqueda` (recuperación), `consultas` (respuesta con citas) y `evaluacion`, más `health`. Cada uno con capas `domain`, `application`, `infrastructure` y `api`.

**Regla de dependencia (se valida en CI con import-linter):** `api → application → domain`, `infrastructure → application → domain`. `domain` y `application` no importan FastAPI, SQLAlchemy, Pydantic, httpx ni el cliente de ningún modelo de IA.

Si más adelante una pieza de un framework de orquestación resuelve algo concreto (por ejemplo, un divisor de texto), entra como adaptador en `infrastructure`, nunca en el dominio.

## Consecuencias

* Positivas: el dominio se testea sin base, sin red y sin modelo; los límites se auditan en CI; cambiar de modelo o de base es cambiar un adaptador.
* Negativas / costos aceptados: hay que escribir a mano piezas que un framework trae hechas (división en fragmentos, armado del prompt).
* Riesgos: reinventar mal algo resuelto. Mitigación: seguir los enfoques documentados y medir con la evaluación (ADR-0005).

## Referencias

* import-linter: contratos de capas verificables en CI.
