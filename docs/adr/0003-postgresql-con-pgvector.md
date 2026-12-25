# ADR-0003: PostgreSQL con pgvector para guardar y buscar la normativa

* **Estado:** Aceptado
* **Fecha:** 2026-12-25

## Contexto

Hay que guardar las normas, sus fragmentos y el vector de cada fragmento, y buscar los fragmentos más parecidos a una pregunta. La búsqueda tiene que poder filtrar por datos de la norma (vigencia, organismo, tipo) y combinarse con búsqueda por palabras, porque en normativa importan los términos exactos ("RG 4291", "factura C").

## Opciones consideradas

### Opción A: PostgreSQL con la extensión pgvector
* Pros: una sola base para datos y vectores; transacciones, restricciones y SQL para filtrar; búsqueda por palabras en español incluida en PostgreSQL; la herramienta más extendida para RAG sobre una base relacional.
* Contras: con millones de vectores, una base vectorial dedicada rinde más.

### Opción B: una base vectorial dedicada (Qdrant, Chroma)
* Pros: hecha para esto; buen rendimiento a gran escala.
* Contras: un segundo almacén que mantener sincronizado con los datos de las normas; dos copias de la verdad.

### Opción C: índice en memoria (FAISS) guardado en un archivo
* Pros: simple y rápido.
* Contras: sin transacciones ni filtros por metadatos; hay que reconstruirlo entero ante cada cambio.

## Decisión

Opción A, con la imagen `pgvector/pgvector` de PostgreSQL 18, fijada por digest en el compose y en la CI. El volumen previsto (miles de fragmentos) está lejos del punto donde una base dedicada se justifica.

## Consecuencias

* Positivas: una sola fuente de verdad; búsqueda híbrida (vectores más palabras) con SQL; los tests de integración corren contra la misma imagen que el desarrollo.
* Negativas / costos aceptados: la imagen oficial de PostgreSQL no trae pgvector, así que se usa la del proyecto pgvector.
* Riesgos: si el corpus creciera mucho, revisar el tipo de índice (HNSW o IVFFlat) con una medición.

## Referencias

* pgvector, repositorio y documentación oficial.
