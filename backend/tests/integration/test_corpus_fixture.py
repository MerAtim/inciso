"""Cargar y exportar el fixture contra PostgreSQL real, con ids de portal propios."""

from collections.abc import AsyncIterator, Sequence

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from inciso.evaluation.infrastructure.corpus_fixture import (
    FixtureError,
    FixtureNorm,
    export_corpus,
    load_corpus,
)
from inciso.normativa.domain.embedding import Embedding
from inciso.normativa.infrastructure.sql_fragment_index import SqlAlchemyFragmentIndex
from inciso.normativa.infrastructure.tables import norms
from tests.fixture_fakes import MODEL, small_fixture

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

TEST_PORTAL_ID = 9_400_000


@pytest.fixture
async def engine(database_url: str) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(database_url)
    try:
        yield engine
    finally:
        async with engine.begin() as connection:
            await connection.execute(delete(norms).where(norms.c.portal_id == TEST_PORTAL_ID))
        await engine.dispose()


async def test_a_loaded_fixture_exports_the_same(engine: AsyncEngine) -> None:
    fixture = small_fixture(TEST_PORTAL_ID)

    await load_corpus(engine, fixture)
    exported = await export_corpus(engine, MODEL)

    assert _mine(exported) == [fixture.norms[0]]


async def test_only_in_force_fragments_get_vectors(engine: AsyncEngine) -> None:
    await load_corpus(engine, small_fixture(TEST_PORTAL_ID))

    found = await SqlAlchemyFragmentIndex(engine).semantic(Embedding(MODEL, (1.0, 0.0)), 10)

    assert len(found) == 1
    assert found[0][1] == pytest.approx(0.5 / (0.5**2 + 0.25**2) ** 0.5)


def _mine(exported: Sequence[FixtureNorm]) -> list[FixtureNorm]:
    return [norm for norm in exported if norm.reference.portal_id == TEST_PORTAL_ID]


async def test_loading_twice_changes_nothing(engine: AsyncEngine) -> None:
    fixture = small_fixture(TEST_PORTAL_ID)

    await load_corpus(engine, fixture)
    await load_corpus(engine, fixture)

    assert _mine(await export_corpus(engine, MODEL)) == [fixture.norms[0]]


async def test_a_norm_stored_with_other_fragments_is_not_mixed(engine: AsyncEngine) -> None:
    await load_corpus(engine, small_fixture(TEST_PORTAL_ID))

    with pytest.raises(FixtureError, match="otros fragmentos"):
        await load_corpus(engine, small_fixture(TEST_PORTAL_ID, text="Otro texto."))
