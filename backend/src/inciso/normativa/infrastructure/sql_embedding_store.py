"""Adaptador: los vectores de los fragmentos en PostgreSQL con pgvector."""

from collections.abc import Sequence

from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

from inciso.normativa.application.embed_corpus import PendingFragment
from inciso.normativa.domain.embedding import Embedding
from inciso.normativa.infrastructure.tables import fragment_embeddings, fragments


class SqlAlchemyEmbeddingStore:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def pending(self, model: str) -> list[PendingFragment]:
        has_vector = exists().where(
            fragment_embeddings.c.fragment_id == fragments.c.id,
            fragment_embeddings.c.model == model,
        )
        query = (
            select(fragments.c.id, fragments.c.headings, fragments.c.text)
            .where(fragments.c.in_force, ~has_vector)
            .order_by(fragments.c.id)
        )
        async with self._engine.connect() as connection:
            rows = await connection.execute(query)
            return [PendingFragment(row.id, tuple(row.headings), row.text) for row in rows]

    async def save(self, vectors: Sequence[tuple[int, Embedding]]) -> None:
        if not vectors:
            return
        values = [
            {
                "fragment_id": fragment_id,
                "model": embedding.model,
                "dimensions": embedding.dimensions,
                "embedding": list(embedding.values),
            }
            for fragment_id, embedding in vectors
        ]
        # Si otra corrida ya guardó el vector de un fragmento, se conserva ese.
        statement = insert(fragment_embeddings).on_conflict_do_nothing()
        async with self._engine.begin() as connection:
            await connection.execute(statement, values)
