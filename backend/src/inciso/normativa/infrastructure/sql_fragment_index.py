"""Adaptador: las búsquedas de fragmentos en PostgreSQL, con pgvector y texto completo."""

from collections.abc import Sequence

from sqlalchemy import bindparam, select, text
from sqlalchemy.ext.asyncio import AsyncEngine

from inciso.normativa.application.search_normativa import StoredFragment
from inciso.normativa.domain.embedding import Embedding
from inciso.normativa.infrastructure.tables import fragment_embeddings, fragments, norms

# BM25, la fórmula clásica de los buscadores, con sus valores habituales. ts_rank, el ranking
# que trae PostgreSQL, no mira qué tan rara es cada palabra: "factura" está en casi todo el
# corpus y pesaría lo mismo que "monotributista". Con ts_rank, la búsqueda híbrida salía peor
# que solo vectores (ADR-0009).
BM25_K1 = 1.2  # cuánto suma repetir una palabra: con más repeticiones, cada una suma menos
BM25_B = 0.75  # cuánto se castiga a los fragmentos largos, que tienen más palabras por azar

# Pide cualquiera de las palabras de la pregunta, ya reducidas a su raíz y sin las vacías
# ("de", "la"): una pregunta en lenguaje natural casi nunca tiene todas en un artículo.
# El largo de un fragmento es su cantidad de palabras distintas. Una palabra en los títulos
# (peso A) cuenta doble. Recorre todos los fragmentos vigentes: con unos cientos, tarda
# milisegundos.
BM25 = text("""
WITH query AS (
    SELECT DISTINCT unnest(tsvector_to_array(to_tsvector('spanish'::regconfig, :query))) AS lexeme
),
corpus AS (
    SELECT count(*) AS n, avg(length(search_vector)) AS avgdl FROM fragments WHERE in_force
),
frequency AS (
    SELECT word AS lexeme, ndoc
    FROM ts_stat('SELECT search_vector FROM fragments WHERE in_force')
    WHERE word IN (SELECT lexeme FROM query)
),
terms AS (
    SELECT f.id, length(f.search_vector) AS dl, t.lexeme,
           cardinality(t.weights) + cardinality(array_positions(t.weights, 'A')) AS tf
    FROM fragments AS f, unnest(f.search_vector) AS t
    WHERE f.in_force AND t.lexeme IN (SELECT lexeme FROM query)
)
SELECT terms.id
FROM terms JOIN frequency USING (lexeme) CROSS JOIN corpus
GROUP BY terms.id
ORDER BY sum(
    ln(1 + (corpus.n - frequency.ndoc + 0.5) / (frequency.ndoc + 0.5))
    * terms.tf * (:k1 + 1)
    / (terms.tf + :k1 * (1 - :b + :b * terms.dl / corpus.avgdl))
) DESC, terms.id
LIMIT :limit
""")


class SqlAlchemyFragmentIndex:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def semantic(self, query: Embedding, limit: int) -> list[tuple[int, float]]:
        # Sin índice HNSW: con unos cientos de fragmentos, recorrerlos todos es exacto y rápido.
        distance = fragment_embeddings.c.embedding.cosine_distance(list(query.values))
        statement = (
            select(fragments.c.id, (1 - distance).label("similarity"))
            .join(fragment_embeddings, fragment_embeddings.c.fragment_id == fragments.c.id)
            .where(fragments.c.in_force, fragment_embeddings.c.model == query.model)
            .order_by(distance, fragments.c.id)
            .limit(limit)
        )
        async with self._engine.connect() as connection:
            rows = await connection.execute(statement)
            return [(row.id, float(row.similarity)) for row in rows]

    async def lexical(self, text: str, limit: int) -> list[int]:
        async with self._engine.connect() as connection:
            parameters = {"query": text, "limit": limit, "k1": BM25_K1, "b": BM25_B}
            rows = await connection.execute(BM25, parameters)
            return list(rows.scalars())

    async def fetch(self, ids: Sequence[int]) -> list[StoredFragment]:
        if not ids:
            return []
        statement = (
            select(
                fragments.c.id,
                norms.c.short_name,
                fragments.c.provision,
                fragments.c.annex,
                fragments.c.headings,
                fragments.c.text,
                norms.c.source_url,
            )
            .join(norms)
            .where(fragments.c.id.in_(bindparam("ids", expanding=True)))
        )
        async with self._engine.connect() as connection:
            rows = await connection.execute(statement, {"ids": list(ids)})
            return [
                StoredFragment(
                    row.id,
                    row.short_name,
                    row.provision,
                    row.annex,
                    tuple(row.headings),
                    row.text,
                    row.source_url,
                )
                for row in rows
            ]
