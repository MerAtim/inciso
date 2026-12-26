# ADR-0007: Esquema de la normativa y migraciones

* **Estado:** Aceptado
* **Fecha:** 2026-12-26

## Contexto

La ingesta (fase 1) tiene que guardar cada norma, sus fragmentos y, desde el sprint 3, el vector de cada fragmento. Todavía no está elegido el modelo de embeddings, así que tampoco se conoce la dimensión de los vectores. El esquema tiene que poder cambiar de forma controlada y verificable.

## Decisión

### Migraciones con Alembic
* Cada cambio del esquema es una migración versionada en `backend/migrations/versions/`, con número correlativo (`0001`, `0002`).
* La CI y el hook `pre-push` aplican las migraciones, comparan el modelo con la base (`alembic check`, que falla si hay diferencias), las revierten hasta el principio y las vuelven a aplicar. Así toda migración prueba también su vuelta atrás.
* La migración inicial activa la extensión `vector`. Al revertir no se la borra: es de la base, no de la migración.

### Tablas
| Tabla | Qué guarda |
|---|---|
| `norms` | Cada norma del corpus: su id en el portal, la URL, la fecha de descarga, la huella del texto y la última modificatoria incorporada. |
| `fragments` | Cada fragmento: su posición, la disposición (artículo o sección de anexo), los incisos, los títulos que lo contienen, el texto, su huella y las normas que lo modificaron. |
| `fragment_embeddings` | El vector de cada fragmento **por modelo**: clave primaria (fragmento, modelo). |

* Las reglas de los datos se validan también en la base, con restricciones `CHECK`: huellas SHA-256 en hexadecimal, posiciones no negativas, texto no vacío, última modificatoria completa (norma y fecha juntas) y vector con la dimensión que declara.
* Borrar una norma borra sus fragmentos y sus vectores (`ON DELETE CASCADE`): un fragmento no tiene sentido sin su norma.
* Cada norma guarda la huella SHA-256 de su texto y la de sus fragmentos (migración `0002`). La ingesta compara la de los fragmentos: si no cambió, no reescribe la norma y sus vectores se conservan; si cambió (porque cambió el texto o la forma de dividirlo), reemplaza los fragmentos y los vectores viejos se borran en cascada.
* Las modificatorias de un fragmento se guardan como lista JSON: se muestran junto a la cita, no se consultan por sus partes, y una tabla propia no aportaría nada.

### Vectores sin dimensión fija
La columna `embedding` es `vector` sin dimensión, con una restricción que exige que coincida con la columna `dimensions`. Así conviven vectores de modelos distintos, lo que permite comparar modelos con el set de evaluación (sprint 3) sin migrar el esquema. El índice HNSW sí necesita una dimensión fija: se va a crear como índice parcial por modelo (`WHERE model = '...'`, con conversión a `vector(n)`) cuando el modelo esté elegido, en su propia migración.

### Simplificación registrada: un solo rol de base
Las migraciones y la API usan el mismo rol de PostgreSQL. En Rinde se separaron (el rol de la API no puede cambiar el esquema), y es la buena práctica cuando la aplicación se despliega y atiende a terceros. Inciso corre en la máquina de quien lo usa, no guarda datos de personas y su base solo contiene normativa pública que se reconstruye con la ingesta. Si Inciso se despliega como servicio, se separan los roles antes de publicarlo.

## Consecuencias

* Positivas: el esquema se reconstruye desde cero y se revierte en cada CI; la base rechaza datos inválidos aunque el código tenga un error; cambiar de modelo de embeddings no requiere migrar.
* Negativas / costos aceptados: hasta que exista el índice parcial, una búsqueda por vectores recorre toda la tabla. Con unos 300 fragmentos no se nota.

## Referencias

* Alembic, documentación de `alembic check` y de autogenerate.
* pgvector, documentación sobre índices HNSW con expresiones e índices parciales.
* Rinde, ADR-0037 (roles separados para migraciones y API).
