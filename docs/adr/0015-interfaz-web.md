# ADR-0015: Interfaz web

* **Estado:** Aceptado
* **Fecha:** 2026-12-28

## Contexto

El sprint 7 suma una interfaz web mínima: una pantalla para hacer una pregunta y ver la respuesta con sus citas, o "no encontré". Usa el endpoint `POST /api/consultas` (#39), que ya devuelve todo armado: el texto, las fuentes salidas de la base y el aviso. La página no decide nada: muestra lo que dice la API.

Lo que entra en la pantalla viene, en parte, de un modelo de lenguaje. El ADR-0010 (LLM10) pide que se muestre como texto, nunca como HTML: si un texto con `<img src=x onerror=...>` se mete en la página como HTML, el navegador ejecuta lo que trae. Se probó con Chromium: el mismo texto, puesto como texto, se ve tal cual; puesto como HTML, ejecutó el código escondido.

## Opciones consideradas

### Cómo se hace la página

* **Una página estática servida por la propia API**: HTML, CSS y JavaScript sin compilar, en el mismo origen que la API. No hay otro servidor, ni CORS (el permiso para que una página de otro dominio llame a la API), ni dependencias de npm.
* **Una aplicación aparte, por ejemplo React con Vite.** Componentes y un ecosistema grande, pero suma Node, npm y un paso de compilación en la CI, con sus dependencias como superficie de la cadena de suministro (LLM04). Para una sola pantalla, es más de lo que se usa.
* **HTML armado en el servidor, por ejemplo Jinja2 con htmx.** El servidor escapa el texto al armar el HTML, y es seguro. Pero la respuesta tendría dos formas (JSON para la API y MCP, HTML para la página) y suma htmx, una biblioteca que interpreta atributos del HTML.

### Cómo se prueba

* **Playwright para Python**, que maneja un navegador real desde pytest. Prueba lo que importa, que el navegador no ejecute lo que trae la respuesta, sin sumar otro lenguaje a las herramientas. Versión 1.66.1 (Apache 2.0), probada con Python 3.15. El navegador se descarga en la CI: unos 330 MB, que se guardan en la caché.
* **Tests de JavaScript con Node y un DOM simulado (jsdom).** Más livianos, pero suman Node, y un DOM simulado no es el navegador que aplica la política de seguridad.
* **Solo tests de Python sobre el HTML y las cabeceras.** Rápidos, pero no ejecutan el JavaScript: no prueban lo principal.

## Decisión

* **Una página estática servida por FastAPI** en `/`, con sus archivos en el paquete del backend. JavaScript moderno sin compilar, sin bibliotecas y sin nada cargado de otro dominio (ni fuentes ni CDN).
* **Lo que viene de la API se pone siempre como texto** (`textContent` y elementos creados uno por uno), nunca con `innerHTML` ni nada que interprete HTML. El enlace de cada fuente se usa solo si empieza con `https://www.argentina.gob.ar/`, que es de donde sale el corpus (ADR-0006), y se abre con `rel="noopener noreferrer"`.
* **Cabeceras de seguridad en la página y sus archivos:**
  * CSP (la cabecera que le dice al navegador de dónde puede cargar cada cosa): `default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'`. Sin scripts en línea: aunque algo se colara como HTML, el navegador no ejecutaría su código.
  * `X-Content-Type-Options: nosniff` y `Referrer-Policy: no-referrer`.
  * La documentación interactiva de la API (`/api/docs`, solo en desarrollo) carga archivos de otro dominio y queda fuera de esta CSP.
* **Tests con Playwright para Python**, contra la aplicación con un caso de uso falso, en local y en la CI: una respuesta con HTML se muestra como texto y no se ejecuta, se ven las fuentes y el aviso, cada error tiene su mensaje, y la página se usa con teclado. Un test aparte, sin navegador, comprueba las cabeceras.
* **Accesibilidad desde el HTML:** etiquetas en el campo, el resultado en una región que el lector de pantalla anuncia al llegar (`aria-live`), y foco y contraste visibles. Página en español (`lang="es"`).

## Consecuencias

* Positivas: una sola aplicación que levantar y desplegar, sin CORS ni dependencias de JavaScript. La defensa contra el HTML del modelo tiene dos capas, poner todo como texto y la CSP, y las dos se prueban en un navegador real.
* Negativas / costos aceptados: JavaScript sin tipos ni componentes; alcanza para una pantalla de unas pocas decenas de líneas. La CI suma la descarga del navegador y unos segundos de tests.
* Riesgos: que la página crezca y el JavaScript sin estructura se vuelva difícil de mantener. Mitigación: si se suma una segunda pantalla o estado compartido, se revisa este ADR.

## Supuestos y datos faltantes

* La página y la API se sirven juntas, como hoy. Si se separaran en dos dominios, habría que configurar CORS y revisar la CSP.
* No se midió cuánto suma a la CI el navegador; se mide en el #54.
