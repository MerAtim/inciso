"""Adaptador: guarda las normas y sus fragmentos en PostgreSQL, sin duplicar."""

from collections.abc import Sequence

from sqlalchemy import delete, insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from inciso.normativa.application.ingest_corpus import IngestOutcome, IngestResult, ParsedNorm
from inciso.normativa.domain.fragment import Fragment
from inciso.normativa.infrastructure.tables import fragments, norms


def _norm_values(parsed: ParsedNorm) -> dict[str, object]:
    norm, reference = parsed.norm, parsed.norm.reference
    amendment = norm.last_amendment
    return {
        "portal_id": reference.portal_id,
        "short_name": reference.short_name,
        "number": reference.number,
        "year": reference.year,
        "topic": reference.topic,
        "source_url": norm.source_url,
        "retrieved_at": norm.retrieved_at,
        "text_sha256": norm.text_sha256,
        "fragments_sha256": parsed.fragments_sha256,
        "last_amendment_norm": None if amendment is None else amendment.norm,
        "last_amendment_published_on": None if amendment is None else amendment.published_on,
    }


def _fragment_values(norm_id: int, fragment: Fragment) -> dict[str, object]:
    return {
        "norm_id": norm_id,
        "position": fragment.position,
        "provision": fragment.provision,
        "annex": fragment.annex,
        "incisos": list(fragment.incisos),
        "headings": list(fragment.headings),
        "text": fragment.text,
        "text_sha256": fragment.text_sha256,
        "in_force": fragment.in_force,
        "amendments": [
            {"norm": a.norm, "published_on": a.published_on.isoformat()}
            for a in fragment.amendments
        ],
    }


class SqlAlchemyNormRepository:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def save(self, parsed_norms: Sequence[ParsedNorm]) -> list[IngestResult]:
        # Una sola transacción: o quedan guardadas todas las normas, o ninguna.
        async with self._engine.begin() as connection:
            return [await self._save_one(connection, parsed) for parsed in parsed_norms]

    async def _save_one(self, connection: AsyncConnection, parsed: ParsedNorm) -> IngestResult:
        reference = parsed.norm.reference
        stored = (
            await connection.execute(
                select(norms.c.id, norms.c.fragments_sha256)
                .where(norms.c.portal_id == reference.portal_id)
                .with_for_update()
            )
        ).one_or_none()
        values = _norm_values(parsed)
        if stored is None:
            norm_id: int = (
                await connection.execute(insert(norms).values(values).returning(norms.c.id))
            ).scalar_one()
            outcome = IngestOutcome.NEW
        elif stored.fragments_sha256 == parsed.fragments_sha256:
            # Mismos fragmentos: solo se registra la nueva descarga. Los vectores se conservan.
            await connection.execute(
                update(norms)
                .where(norms.c.id == stored.id)
                .values(retrieved_at=values["retrieved_at"])
            )
            return IngestResult(
                reference.short_name, IngestOutcome.UNCHANGED, len(parsed.fragments)
            )
        else:
            norm_id = stored.id
            await connection.execute(update(norms).where(norms.c.id == norm_id).values(values))
            # Los vectores de los fragmentos viejos se borran en cascada: hay que recalcularlos.
            await connection.execute(delete(fragments).where(fragments.c.norm_id == norm_id))
            outcome = IngestOutcome.UPDATED
        await connection.execute(
            insert(fragments), [_fragment_values(norm_id, f) for f in parsed.fragments]
        )
        return IngestResult(reference.short_name, outcome, len(parsed.fragments))
