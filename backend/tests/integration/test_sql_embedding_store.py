"""Los vectores contra PostgreSQL real. Usa ids de portal propios y los borra al terminar."""

from collections.abc import AsyncIterator
from dataclasses import replace

import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from inciso.normativa.application.ingest_corpus import ParsedNorm
from inciso.normativa.domain.embedding import Embedding
from inciso.normativa.domain.fragment import Paragraph, Provision, build_fragments
from inciso.normativa.domain.norm import NormReference
from inciso.normativa.infrastructure.sql_embedding_store import SqlAlchemyEmbeddingStore
from inciso.normativa.infrastructure.sql_norm_repository import SqlAlchemyNormRepository
from inciso.normativa.infrastructure.tables import fragment_embeddings, fragments, norms
from tests.ingest_fakes import downloaded

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

TEST_PORTAL_ID = 9_200_000
NORM = NormReference(
    short_name="RG 9200/2026", number=9200, year=2026, portal_id=TEST_PORTAL_ID, topic="Prueba"
)
MODEL = "modelo-de-prueba"


@pytest.fixture
async def engine(database_url: str) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(database_url)
    provisions = [
        Provision(label="Artículo 1°", headings=("TÍTULO I",), paragraphs=(Paragraph("Uno."),)),
        Provision(label="Artículo 2°", headings=(), paragraphs=(Paragraph("Dos."),)),
    ]
    built = build_fragments(NORM, provisions)
    repealed = replace(built[1], in_force=False)
    parsed = ParsedNorm(downloaded(NORM, "Uno. Dos."), (built[0], repealed))
    await SqlAlchemyNormRepository(engine).save([parsed])
    try:
        yield engine
    finally:
        async with engine.begin() as connection:
            await connection.execute(delete(norms).where(norms.c.portal_id == TEST_PORTAL_ID))
        await engine.dispose()


async def _test_fragment_ids(engine: AsyncEngine) -> dict[bool, int]:
    async with engine.connect() as connection:
        rows = await connection.execute(
            select(fragments.c.in_force, fragments.c.id)
            .join(norms)
            .where(norms.c.portal_id == TEST_PORTAL_ID)
        )
        return {row.in_force: row.id for row in rows}


async def test_pending_lists_in_force_fragments_without_a_vector(engine: AsyncEngine) -> None:
    ids = await _test_fragment_ids(engine)
    store = SqlAlchemyEmbeddingStore(engine)

    pending = {fragment.id: fragment for fragment in await store.pending(MODEL)}

    assert ids[True] in pending
    assert ids[False] not in pending  # derogado: no se busca, no se vectoriza
    assert pending[ids[True]].headings == ("TÍTULO I",)


async def test_saved_vectors_are_no_longer_pending(engine: AsyncEngine) -> None:
    ids = await _test_fragment_ids(engine)
    store = SqlAlchemyEmbeddingStore(engine)
    vector = Embedding(MODEL, (0.25, 0.5, 1.0))

    await store.save([(ids[True], vector)])
    await store.save([(ids[True], Embedding(MODEL, (9.0, 9.0, 9.0)))])  # repetido: se ignora

    assert ids[True] not in {fragment.id for fragment in await store.pending(MODEL)}
    assert ids[True] in {fragment.id for fragment in await store.pending("otro-modelo")}
    async with engine.connect() as connection:
        row = (
            await connection.execute(
                select(fragment_embeddings.c.dimensions, fragment_embeddings.c.embedding).where(
                    fragment_embeddings.c.fragment_id == ids[True]
                )
            )
        ).one()
    assert row.dimensions == 3
    assert [float(value) for value in row.embedding] == [0.25, 0.5, 1.0]


async def test_saving_nothing_is_fine(engine: AsyncEngine) -> None:
    await SqlAlchemyEmbeddingStore(engine).save([])
