"""Las búsquedas contra PostgreSQL real. Usa ids de portal propios y los borra al terminar.

La base puede tener el corpus ingerido: las palabras de prueba no aparecen en la normativa
y los vectores son de un modelo propio, así que no se mezclan.
"""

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
from inciso.normativa.infrastructure.sql_fragment_index import SqlAlchemyFragmentIndex
from inciso.normativa.infrastructure.sql_norm_repository import SqlAlchemyNormRepository
from inciso.normativa.infrastructure.tables import fragments, norms
from tests.ingest_fakes import downloaded

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

TEST_PORTAL_ID = 9_300_000
NORM = NormReference(
    short_name="RG 9300/2026", number=9300, year=2026, portal_id=TEST_PORTAL_ID, topic="Prueba"
)
MODEL = "modelo-de-prueba"
TEXTS = {
    "Artículo 1°": "Las zanahorias se cosechan por kilo.",
    "Artículo 2°": "Los rabanitos se cosechan por atado.",
    "Artículo 3°": "Las zanahorias y los rabanitos ya no se cosechan.",
}
VECTORS = {"Artículo 1°": (1.0, 0.0), "Artículo 2°": (0.6, 0.8), "Artículo 3°": (1.0, 0.1)}


@pytest.fixture
async def engine(database_url: str) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(database_url)
    provisions = [
        Provision(label=label, headings=("HORTALIZAS",), paragraphs=(Paragraph(text),))
        for label, text in TEXTS.items()
    ]
    built = build_fragments(NORM, provisions)
    repealed = replace(built[2], in_force=False)
    parsed = ParsedNorm(downloaded(NORM, " ".join(TEXTS.values())), (*built[:2], repealed))
    await SqlAlchemyNormRepository(engine).save([parsed])
    ids = await _ids(engine)
    vectors = [(ids[label], Embedding(MODEL, VECTORS[label])) for label in TEXTS]
    await SqlAlchemyEmbeddingStore(engine).save(vectors)
    try:
        yield engine
    finally:
        async with engine.begin() as connection:
            await connection.execute(delete(norms).where(norms.c.portal_id == TEST_PORTAL_ID))
        await engine.dispose()


async def _ids(engine: AsyncEngine) -> dict[str, int]:
    async with engine.connect() as connection:
        rows = await connection.execute(
            select(fragments.c.provision, fragments.c.id)
            .join(norms)
            .where(norms.c.portal_id == TEST_PORTAL_ID)
        )
        return {row.provision: row.id for row in rows}


async def test_semantic_ranks_by_similarity_without_repealed(engine: AsyncEngine) -> None:
    ids = await _ids(engine)
    index = SqlAlchemyFragmentIndex(engine)

    found = await index.semantic(Embedding(MODEL, (1.0, 0.0)), limit=10)

    assert [fragment_id for fragment_id, _ in found] == [ids["Artículo 1°"], ids["Artículo 2°"]]
    assert [round(similarity, 6) for _, similarity in found] == [1.0, 0.6]


async def test_semantic_only_compares_vectors_of_the_same_model(engine: AsyncEngine) -> None:
    index = SqlAlchemyFragmentIndex(engine)

    assert await index.semantic(Embedding("otro-modelo-de-prueba", (1.0, 0.0)), 10) == []


async def test_lexical_finds_any_word_and_ranks_who_has_more(engine: AsyncEngine) -> None:
    ids = await _ids(engine)
    index = SqlAlchemyFragmentIndex(engine)

    found = await index.lexical("¿Cómo se cosechan las zanahorias?", limit=50)

    test_ids = set(ids.values())
    mine = [fragment_id for fragment_id in found if fragment_id in test_ids]
    # El 1 tiene las dos palabras; el 2, solo "cosechan"; el 3 está derogado.
    assert mine == [ids["Artículo 1°"], ids["Artículo 2°"]]


async def test_lexical_with_only_empty_words_finds_nothing(engine: AsyncEngine) -> None:
    assert await SqlAlchemyFragmentIndex(engine).lexical("¿de la que?", limit=10) == []


async def test_fetch_brings_the_fragments_to_cite(engine: AsyncEngine) -> None:
    ids = await _ids(engine)
    index = SqlAlchemyFragmentIndex(engine)

    (fragment,) = await index.fetch([ids["Artículo 1°"]])

    assert fragment.norm == "RG 9300/2026"
    assert fragment.provision == "Artículo 1°"
    assert fragment.annex is None
    assert fragment.headings == ("HORTALIZAS",)
    assert fragment.text == TEXTS["Artículo 1°"]
    assert fragment.source_url == f"https://example.test/{NORM.portal_id}"


async def test_fetch_nothing_is_fine(engine: AsyncEngine) -> None:
    assert await SqlAlchemyFragmentIndex(engine).fetch([]) == []
