"""El repositorio contra PostgreSQL real: inserta, no duplica y reemplaza lo que cambió.

Usa ids de portal propios (desde 9 000 000) y los borra al terminar, para convivir con un
corpus real ya ingerido en la base local.
"""

from collections.abc import AsyncIterator
from dataclasses import replace

import pytest
from sqlalchemy import Select, delete, func, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from inciso.normativa.application.ingest_corpus import IngestOutcome, ParsedNorm
from inciso.normativa.domain.fragment import Paragraph, Provision, build_fragments
from inciso.normativa.domain.norm import NormReference
from inciso.normativa.infrastructure.sql_norm_repository import SqlAlchemyNormRepository
from inciso.normativa.infrastructure.tables import fragment_embeddings, fragments, norms
from tests.ingest_fakes import downloaded

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

TEST_IDS = 9_000_000
NORM_A = NormReference(
    short_name="RG 9001/2026", number=9001, year=2026, portal_id=TEST_IDS + 1, topic="Prueba"
)
NORM_B = NormReference(
    short_name="RG 9002/2026", number=9002, year=2026, portal_id=TEST_IDS + 2, topic="Prueba"
)


def _parsed(reference: NormReference, *articles: str) -> ParsedNorm:
    provisions = [
        Provision(label=f"Artículo {n}°", headings=(), paragraphs=(Paragraph(text=text),))
        for n, text in enumerate(articles, start=1)
    ]
    norm = downloaded(reference, text=" ".join(articles))
    return ParsedNorm(norm=norm, fragments=tuple(build_fragments(reference, provisions)))


@pytest.fixture
async def engine(database_url: str) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(database_url)
    try:
        yield engine
    finally:
        async with engine.begin() as connection:
            await connection.execute(delete(norms).where(norms.c.portal_id >= TEST_IDS))
        await engine.dispose()


async def _scalar(engine: AsyncEngine, query: Select[int]) -> int:
    async with engine.connect() as connection:
        count: int = (await connection.execute(query)).scalar_one()
        return count


async def _fragment_count(engine: AsyncEngine) -> int:
    query = select(func.count()).select_from(fragments.join(norms))
    return await _scalar(engine, query.where(norms.c.portal_id >= TEST_IDS))


async def _embedding_count(engine: AsyncEngine) -> int:
    query = select(func.count()).select_from(fragment_embeddings.join(fragments).join(norms))
    return await _scalar(engine, query.where(norms.c.portal_id >= TEST_IDS))


async def _add_embedding(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        fragment_id = (
            await connection.execute(
                select(fragments.c.id)
                .join(norms)
                .where(norms.c.portal_id == NORM_A.portal_id)
                .limit(1)
            )
        ).scalar_one()
        await connection.execute(
            insert(fragment_embeddings).values(
                fragment_id=fragment_id, model="modelo-a", dimensions=1, embedding=[1.0]
            )
        )


async def test_second_ingestion_changes_nothing_and_keeps_vectors(engine: AsyncEngine) -> None:
    repository = SqlAlchemyNormRepository(engine)
    batch = [_parsed(NORM_A, "Uno.", "Dos."), _parsed(NORM_B, "Tres.")]

    first = await repository.save(batch)
    await _add_embedding(engine)
    second = await repository.save(batch)

    assert [r.outcome for r in first] == [IngestOutcome.NEW, IngestOutcome.NEW]
    assert [r.outcome for r in second] == [IngestOutcome.UNCHANGED, IngestOutcome.UNCHANGED]
    assert await _fragment_count(engine) == 3
    assert await _embedding_count(engine) == 1


async def test_a_changed_norm_replaces_its_fragments_and_drops_its_vectors(
    engine: AsyncEngine,
) -> None:
    repository = SqlAlchemyNormRepository(engine)
    await repository.save([_parsed(NORM_A, "Uno.", "Dos.")])
    await _add_embedding(engine)

    (result,) = await repository.save([_parsed(NORM_A, "Uno modificado.")])

    assert result.outcome == IngestOutcome.UPDATED
    assert result.fragments == 1
    assert await _fragment_count(engine) == 1
    assert await _embedding_count(engine) == 0


async def test_saves_nothing_if_one_norm_is_rejected_by_the_database(
    engine: AsyncEngine,
) -> None:
    valid = _parsed(NORM_A, "Uno.")
    # Un año fuera de rango lo rechaza una restricción de la base, después de guardar NORM_A.
    invalid_reference = replace(NORM_B, year=1800)
    invalid = _parsed(invalid_reference, "Dos.")

    with pytest.raises(IntegrityError, match="year_plausible"):
        await SqlAlchemyNormRepository(engine).save([valid, invalid])

    assert await _fragment_count(engine) == 0


async def test_saves_whether_each_fragment_is_in_force(engine: AsyncEngine) -> None:
    parsed = _parsed(NORM_A, "ARTÍCULO 1°.- Vigente.", "ARTÍCULO 2°.- Derogado.")
    repealed = replace(parsed.fragments[1], in_force=False)
    parsed = replace(parsed, fragments=(parsed.fragments[0], repealed))

    await SqlAlchemyNormRepository(engine).save([parsed])

    async with engine.connect() as connection:
        rows = await connection.execute(
            select(fragments.c.position, fragments.c.in_force)
            .join(norms)
            .where(norms.c.portal_id == NORM_A.portal_id)
            .order_by(fragments.c.position)
        )
        assert rows.all() == [(0, True), (1, False)]
