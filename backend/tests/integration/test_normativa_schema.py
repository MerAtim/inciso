"""Reglas del esquema de la normativa, contra un PostgreSQL real con las migraciones aplicadas.

Cada test trabaja dentro de una transacción que se revierte: no deja datos en la base.
"""

from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest
from sqlalchemy import Select, func, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from inciso.normativa.infrastructure.tables import fragment_embeddings, fragments, norms

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

SHA = "a" * 64
# Un id que no existe en el portal: la base local puede tener el corpus real ingerido.
TEST_PORTAL_ID = 9_100_000


@pytest.fixture
async def connection(database_url: str) -> AsyncIterator[AsyncConnection]:
    engine = create_async_engine(database_url)
    async with engine.connect() as connection:
        transaction = await connection.begin()
        try:
            yield connection
        finally:
            await transaction.rollback()
    await engine.dispose()


async def _norm(connection: AsyncConnection) -> int:
    result = await connection.execute(
        insert(norms)
        .values(
            portal_id=TEST_PORTAL_ID,
            short_name="RG 9100000/2018",
            number=9_100_000,
            year=2018,
            topic="Factura electrónica",
            source_url="https://example.test/norma",
            retrieved_at=datetime(2026, 12, 25, tzinfo=UTC),
            text_sha256=SHA,
            fragments_sha256=SHA,
        )
        .returning(norms.c.id)
    )
    norm_id: int = result.scalar_one()
    return norm_id


async def _fragment(connection: AsyncConnection, norm_id: int, position: int = 0) -> int:
    result = await connection.execute(
        insert(fragments)
        .values(
            norm_id=norm_id,
            position=position,
            provision="Artículo 8°",
            incisos=["a)", "b)"],
            headings=["TÍTULO I"],
            text="ARTÍCULO 8°.- Pautas.",
            text_sha256=SHA,
            amendments=[{"norm": "RG 5893/2026", "published_on": "2026-08-31"}],
            in_force=True,
        )
        .returning(fragments.c.id)
    )
    fragment_id: int = result.scalar_one()
    return fragment_id


async def test_a_fragment_keeps_vectors_of_different_models(connection: AsyncConnection) -> None:
    fragment_id = await _fragment(connection, await _norm(connection))

    await connection.execute(
        insert(fragment_embeddings),
        [
            {
                "fragment_id": fragment_id,
                "model": "modelo-a",
                "dimensions": 3,
                "embedding": [0.1, 0.2, 0.3],
            },
            {
                "fragment_id": fragment_id,
                "model": "modelo-b",
                "dimensions": 2,
                "embedding": [0.5, 0.5],
            },
        ],
    )

    rows = await connection.execute(
        select(fragment_embeddings.c.model, fragment_embeddings.c.dimensions).order_by(
            fragment_embeddings.c.model
        )
    )
    assert rows.all() == [("modelo-a", 3), ("modelo-b", 2)]


async def test_rejects_a_vector_that_does_not_match_its_dimensions(
    connection: AsyncConnection,
) -> None:
    fragment_id = await _fragment(connection, await _norm(connection))

    with pytest.raises(IntegrityError, match="embedding_matches_dimensions"):
        await connection.execute(
            insert(fragment_embeddings).values(
                fragment_id=fragment_id, model="modelo-a", dimensions=4, embedding=[0.1, 0.2]
            )
        )


async def test_rejects_two_fragments_in_the_same_position(connection: AsyncConnection) -> None:
    norm_id = await _norm(connection)
    await _fragment(connection, norm_id, position=0)

    with pytest.raises(IntegrityError, match="uq_fragments_norm_id_position"):
        await _fragment(connection, norm_id, position=0)


async def test_rejects_an_incomplete_last_amendment(connection: AsyncConnection) -> None:
    norm_id = await _norm(connection)

    with pytest.raises(IntegrityError, match="last_amendment_complete"):
        await connection.execute(
            norms.update().where(norms.c.id == norm_id).values(last_amendment_norm="RG 1/2026")
        )


async def test_deleting_a_norm_deletes_its_fragments_and_vectors(
    connection: AsyncConnection,
) -> None:
    norm_id = await _norm(connection)
    fragment_id = await _fragment(connection, norm_id)
    await connection.execute(
        insert(fragment_embeddings).values(
            fragment_id=fragment_id, model="modelo-a", dimensions=1, embedding=[1.0]
        )
    )

    await connection.execute(norms.delete().where(norms.c.id == norm_id))

    remaining = await connection.execute(select(func.count()).select_from(fragment_embeddings))
    assert remaining.scalar_one() == 0


async def test_the_search_vector_indexes_headings_and_text_in_spanish(
    connection: AsyncConnection,
) -> None:
    fragment_id = await _fragment(connection, await _norm(connection))

    def matches(query: str) -> Select[int]:
        return select(fragments.c.id).where(
            fragments.c.id == fragment_id,
            fragments.c.search_vector.op("@@")(func.websearch_to_tsquery("spanish", query)),
        )

    # "pauta" encuentra "Pautas" (raíz en español) y "título" encuentra el encabezado.
    assert (await connection.execute(matches("pauta"))).scalar_one_or_none() == fragment_id
    assert (await connection.execute(matches("título"))).scalar_one_or_none() == fragment_id
    assert (await connection.execute(matches("remito"))).scalar_one_or_none() is None


async def test_a_fragment_requires_its_validity(connection: AsyncConnection) -> None:
    norm_id = await _norm(connection)

    with pytest.raises(IntegrityError, match="in_force"):
        await connection.execute(
            insert(fragments).values(
                norm_id=norm_id, position=0, provision="Artículo 1°", text="x", text_sha256=SHA
            )
        )
