# ADR-0006: Fuente y corpus inicial de la normativa

* **Estado:** Aceptado
* **Fecha:** 2026-12-25

## Contexto

Inciso responde citando norma, artículo e inciso, así que necesita el texto de cada norma tal como rige hoy, con la indicación de qué norma modificó cada parte. La normativa de facturación electrónica cambia seguido: solo en 2026, la RG 4291 fue modificada por la RG 5866 (junio) y la RG 5893 (agosto). Hay que decidir de dónde se toma el texto, en qué condiciones se puede reutilizar y qué normas entran primero.

## Opciones consideradas

### Opción A: Biblioteca Electrónica de ARCA (biblioteca.afip.gob.ar)
* Pros: es la fuente del propio organismo y tiene texto actualizado.
* Contras: los términos de uso del portal (Disposición AFIP 74/2022, anexo) dicen que sus páginas no se pueden reproducir en otro sitio (E.a), que los enlaces solo pueden ir a la página de inicio salvo autorización expresa (E.b) y que el organismo fija límites al acceso no interactivo (F.3). No publica `robots.txt`. No declara ninguna licencia de reutilización.

### Opción B: Boletín Oficial
* Pros: es el texto con validez oficial.
* Contras: publica cada norma tal como salió, no el texto vigente. Reconstruir el texto actualizado aplicando a mano cada modificatoria es propenso a errores, y un error ahí se convierte en una cita equivocada.

### Opción C: portal de normativa de argentina.gob.ar (InfoLEG, Ministerio de Justicia)
* Pros: publica el texto actualizado de cada norma en HTML, con los anexos incluidos y una nota en cada parte modificada (por ejemplo: "Párrafo incorporado por art. 3° de la Resolución General N° 5893/2026 ... B.O. 31/08/2026"). Al 25 de diciembre de 2026, el texto de la RG 4291 ya incorpora la RG 5893. Los términos y condiciones de argentina.gob.ar licencian sus contenidos bajo Creative Commons Atribución 4.0 Internacional, excepto cuando se declare lo contrario. Las páginas de normativa no declaran lo contrario, y su propio pie lo confirma: "Los contenidos de Argentina.gob.ar están licenciados bajo Creative Commons Atribución 4.0 Internacional". Su `robots.txt` no excluye `/normativa` y pide `Crawl-delay: 10`.
* Contras: el texto actualizado de InfoLEG es informativo; el de validez oficial sigue siendo el del Boletín Oficial. Puede haber unos días de demora entre la publicación de una modificatoria y su incorporación.

## Decisión

Opción C. Reglas de uso:

* Se descarga solo la página `/normativa/nacional/norma-<id>/actualizacion` de cada norma. No se descargan PDF ni archivos de `/sites/default/files/infoleg/`, que el `robots.txt` excluye.
* Un pedido cada 10 segundos como mínimo, con un `User-Agent` que identifica al proyecto, con timeout y sin reintentos agresivos.
* Cada norma guarda su URL, la fecha de descarga, la última modificatoria incorporada y una huella SHA-256 de su texto (no del HTML, que trae partes que cambian en cada pedido), para saber si la norma cambió entre dos descargas. Cada respuesta enlaza a la página de la norma en argentina.gob.ar, como pide la licencia (atribución), y aclara que el texto oficial es el del Boletín Oficial.
* Los textos descargados no se suben al repositorio: se descargan de forma reproducible. La única excepción es el fixture de la evaluación (`backend/evaluation/fixture.json`, actualizado el 2026-12-26): los fragmentos con sus vectores, para que la CI mida la búsqueda sin descargar la normativa (ADR-0005). La licencia CC BY 4.0 permite reproducirlos con atribución, y el archivo la lleva en su campo `attribution`, con el enlace a la fuente y a la licencia.
* La Biblioteca de ARCA queda solo como referencia de consulta manual, para cruzar dudas, nunca como fuente automatizada.

### Corpus inicial

Las normas que regulan quién factura electrónicamente, cómo y con qué comprobantes:

| Norma | Tema | Id en el portal |
|---|---|---|
| RG 4291/2018 | Régimen especial de emisión y almacenamiento electrónico de comprobantes (factura electrónica, CAE, puntos de venta) | 313088 |
| RG 4290/2018 | Emisión de comprobantes: quiénes deben emitirlos y por qué medio | 313087 |
| RG 1415/2003 | Régimen general de emisión de comprobantes: clases (A, B, C, M), requisitos y registración | 81316 |
| RG 4367/2018 | Facturas de Crédito Electrónicas MiPyMEs | 317926 |

Las modificatorias (como la RG 5614 de transparencia fiscal o la RG 5893) no entran por separado: su contenido ya está incorporado en el texto actualizado de las normas que modifican.

Quedan para una versión posterior del corpus: controladores fiscales (RG 3561), exportación (RG 4401), CAEA (RG 2926) y la Ley 27.440. La lista que usa el código está en `backend/src/inciso/normativa/corpus.toml`. Sumar una norma es agregarla ahí y en esta tabla, y volver a correr la ingesta y la evaluación.

## Consecuencias

* Positivas: texto vigente con trazabilidad de cada cambio, licencia explícita que permite reutilizar con atribución, y una fuente que se puede descargar respetando sus reglas.
* Negativas / costos aceptados: dependemos de que InfoLEG mantenga su texto actualizado; cada respuesta tiene que aclarar que el texto oficial es el del Boletín Oficial. El ritmo de un pedido cada 10 segundos hace que una ingesta completa tarde algunos minutos.
* A vigilar: que argentina.gob.ar cambie la estructura de sus páginas o su licencia. La descarga valida lo que recibe y falla en voz alta si el formato cambia.

## Referencias

* Términos y condiciones de argentina.gob.ar, sección Propiedad intelectual (licencia CC BY 4.0).
* `https://www.argentina.gob.ar/robots.txt`, consultado el 2026-12-25.
* Disposición AFIP 74/2022, anexo: términos y condiciones de acceso y uso de los sistemas y servicios.
* RG 4291/2018, texto actualizado: `https://www.argentina.gob.ar/normativa/nacional/norma-313088/actualizacion`.
