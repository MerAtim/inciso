"""El fixture de la evaluación: el corpus con sus vectores y los de las preguntas, en un JSON.

Con él, la CI mide la búsqueda contra PostgreSQL sin descargar la normativa ni correr Ollama
(ADR-0005). Lo genera inciso.export_fixture y lo carga inciso.check_retrieval.

Los vectores van en float32 codificado en base64: es la precisión con la que los guarda
pgvector, así que no se pierde nada, y ocupa la mitad que escribir cada número.
"""

import base64
import json
import struct
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from inciso.normativa.application.embedding_model import EmbeddingError
from inciso.normativa.domain.embedding import Embedding
from inciso.normativa.domain.fragment import Fragment, fragments_sha256
from inciso.normativa.domain.norm import Amendment, NormReference
from inciso.normativa.infrastructure.sql_norm_repository import fragment_values
from inciso.normativa.infrastructure.tables import fragment_embeddings, fragments, norms

FORMAT_VERSION = 1
ATTRIBUTION = (
    "Los textos de las normas provienen de argentina.gob.ar "
    "(https://www.argentina.gob.ar/normativa) y se reproducen bajo la licencia "
    "Creative Commons Atribución 4.0 Internacional "
    "(https://creativecommons.org/licenses/by/4.0/deed.es). Se dividieron en fragmentos para "
    "la evaluación de Inciso. El texto oficial es el publicado en el Boletín Oficial."
)

type Vector = tuple[float, ...]


class FixtureError(Exception):
    """El fixture no se puede leer o no coincide con la base."""


@dataclass(frozen=True, slots=True)
class FixtureNorm:
    reference: NormReference
    source_url: str
    retrieved_at: datetime
    text_sha256: str
    last_amendment: Amendment | None
    fragments: tuple[Fragment, ...]
    # Uno por fragmento; None en los derogados, que no se vectorizan.
    vectors: tuple[Vector | None, ...]


@dataclass(frozen=True, slots=True)
class CorpusFixture:
    model: str
    norms: tuple[FixtureNorm, ...]
    # Vector de cada pregunta del set, por su texto.
    queries: Mapping[str, Vector]


def encode_vector(values: Sequence[float]) -> str:
    return base64.b64encode(struct.pack(f"<{len(values)}f", *values)).decode("ascii")


def decode_vector(encoded: str) -> Vector:
    raw = base64.b64decode(encoded, validate=True)
    if not raw or len(raw) % 4:
        msg = "Vector mal codificado en el fixture"
        raise FixtureError(msg)
    return struct.unpack(f"<{len(raw) // 4}f", raw)


def to_json(fixture: CorpusFixture, question_ids: Mapping[str, str]) -> str:
    """El fixture como JSON. question_ids da el id de cada pregunta, para leerlo a mano."""
    document = {
        "version": FORMAT_VERSION,
        "attribution": ATTRIBUTION,
        "model": fixture.model,
        "norms": [_norm_json(norm) for norm in fixture.norms],
        "questions": [
            {"id": question_ids.get(text, ""), "text": text, "vector": encode_vector(vector)}
            for text, vector in fixture.queries.items()
        ],
    }
    return json.dumps(document, ensure_ascii=False, indent=1) + "\n"


def _norm_json(norm: FixtureNorm) -> dict[str, object]:
    reference, amendment = norm.reference, norm.last_amendment
    return {
        "short_name": reference.short_name,
        "number": reference.number,
        "year": reference.year,
        "portal_id": reference.portal_id,
        "topic": reference.topic,
        "source_url": norm.source_url,
        "retrieved_at": norm.retrieved_at.isoformat(),
        "text_sha256": norm.text_sha256,
        "last_amendment": None if amendment is None else _amendment_json(amendment),
        "fragments": [
            {
                "position": fragment.position,
                "provision": fragment.provision,
                "annex": fragment.annex,
                "incisos": list(fragment.incisos),
                "headings": list(fragment.headings),
                "text": fragment.text,
                "amendments": [_amendment_json(a) for a in fragment.amendments],
                "in_force": fragment.in_force,
                "vector": None if vector is None else encode_vector(vector),
            }
            for fragment, vector in zip(norm.fragments, norm.vectors, strict=True)
        ],
    }


def _amendment_json(amendment: Amendment) -> dict[str, str]:
    return {"norm": amendment.norm, "published_on": amendment.published_on.isoformat()}


def from_json(text: str) -> CorpusFixture:
    try:
        document = json.loads(text)
        if document["version"] != FORMAT_VERSION:
            msg = f"Versión de fixture {document['version']}; se esperaba {FORMAT_VERSION}"
            raise FixtureError(msg)
        return CorpusFixture(
            model=document["model"],
            norms=tuple(_norm_from(norm) for norm in document["norms"]),
            queries={q["text"]: decode_vector(q["vector"]) for q in document["questions"]},
        )
    except (KeyError, TypeError, ValueError) as exc:
        msg = f"Fixture inválido: {exc!r}"
        raise FixtureError(msg) from exc


def _norm_from(data: dict[str, Any]) -> FixtureNorm:
    reference = NormReference(
        short_name=data["short_name"],
        number=data["number"],
        year=data["year"],
        portal_id=data["portal_id"],
        topic=data["topic"],
    )
    built = [
        (
            Fragment(
                norm=reference,
                position=f["position"],
                provision=f["provision"],
                annex=f["annex"],
                incisos=tuple(f["incisos"]),
                headings=tuple(f["headings"]),
                text=f["text"],
                amendments=tuple(_amendment_from(a) for a in f["amendments"]),
                in_force=f["in_force"],
            ),
            None if f["vector"] is None else decode_vector(f["vector"]),
        )
        for f in data["fragments"]
    ]
    amendment = data["last_amendment"]
    return FixtureNorm(
        reference=reference,
        source_url=data["source_url"],
        retrieved_at=datetime.fromisoformat(data["retrieved_at"]),
        text_sha256=data["text_sha256"],
        last_amendment=None if amendment is None else _amendment_from(amendment),
        fragments=tuple(fragment for fragment, _ in built),
        vectors=tuple(vector for _, vector in built),
    )


def _amendment_from(data: dict[str, str]) -> Amendment:
    return Amendment(data["norm"], date.fromisoformat(data["published_on"]))


async def export_corpus(engine: AsyncEngine, model: str) -> tuple[FixtureNorm, ...]:
    """Las normas guardadas con sus fragmentos y los vectores de ese modelo."""
    async with engine.connect() as connection:
        norm_rows = (await connection.execute(select(norms).order_by(norms.c.id))).all()
        return tuple([await _export_norm(connection, row, model) for row in norm_rows])


async def _export_norm(connection: AsyncConnection, row: Any, model: str) -> FixtureNorm:
    reference = NormReference(row.short_name, row.number, row.year, row.portal_id, row.topic)
    vector_of_model = fragment_embeddings.c.model == model
    query = (
        select(fragments, fragment_embeddings.c.embedding)
        .outerjoin(
            fragment_embeddings,
            (fragment_embeddings.c.fragment_id == fragments.c.id) & vector_of_model,
        )
        .where(fragments.c.norm_id == row.id)
        .order_by(fragments.c.position)
    )
    rows = (await connection.execute(query)).all()
    amendment = None
    if row.last_amendment_norm is not None:
        amendment = Amendment(row.last_amendment_norm, row.last_amendment_published_on)
    return FixtureNorm(
        reference=reference,
        source_url=row.source_url,
        retrieved_at=row.retrieved_at,
        text_sha256=row.text_sha256,
        last_amendment=amendment,
        fragments=tuple(_fragment_from_row(reference, f) for f in rows),
        vectors=tuple(
            None if f.embedding is None else tuple(map(float, f.embedding)) for f in rows
        ),
    )


def _fragment_from_row(reference: NormReference, row: Any) -> Fragment:
    return Fragment(
        norm=reference,
        position=row.position,
        provision=row.provision,
        annex=row.annex,
        incisos=tuple(row.incisos),
        headings=tuple(row.headings),
        text=row.text,
        amendments=tuple(_amendment_from(a) for a in row.amendments),
        in_force=row.in_force,
    )


async def load_corpus(engine: AsyncEngine, fixture: CorpusFixture) -> None:
    """Guarda las normas del fixture con sus vectores, todo o nada.

    Una norma que ya está con los mismos fragmentos se deja como está y solo se suman los
    vectores que falten: así se puede cargar sobre una base con el corpus ingerido. Si está
    con otros fragmentos, falla: la medición no correría sobre el corpus del fixture.
    """
    async with engine.begin() as connection:
        for norm in fixture.norms:
            await _load_norm(connection, norm, fixture.model)


async def _load_norm(connection: AsyncConnection, norm: FixtureNorm, model: str) -> None:
    reference = norm.reference
    expected_sha = fragments_sha256(norm.fragments)
    stored = (
        await connection.execute(
            select(norms.c.id, norms.c.fragments_sha256).where(
                norms.c.portal_id == reference.portal_id
            )
        )
    ).one_or_none()
    if stored is None:
        amendment = norm.last_amendment
        values = {
            "portal_id": reference.portal_id,
            "short_name": reference.short_name,
            "number": reference.number,
            "year": reference.year,
            "topic": reference.topic,
            "source_url": norm.source_url,
            "retrieved_at": norm.retrieved_at,
            "text_sha256": norm.text_sha256,
            "fragments_sha256": expected_sha,
            "last_amendment_norm": None if amendment is None else amendment.norm,
            "last_amendment_published_on": None if amendment is None else amendment.published_on,
        }
        norm_id = (
            await connection.execute(insert(norms).values(values).returning(norms.c.id))
        ).scalar_one()
        rows = [fragment_values(norm_id, fragment) for fragment in norm.fragments]
        await connection.execute(insert(fragments), rows)
    elif stored.fragments_sha256 == expected_sha:
        norm_id = stored.id
    else:
        msg = (
            f"{reference.short_name} está en la base con otros fragmentos que los del fixture."
            " Usá una base sin el corpus o regenerá el fixture con inciso.export_fixture."
        )
        raise FixtureError(msg)
    positions = await connection.execute(
        select(fragments.c.position, fragments.c.id).where(fragments.c.norm_id == norm_id)
    )
    ids = {row.position: row.id for row in positions}
    vectors = [
        {
            "fragment_id": ids[fragment.position],
            "model": model,
            "dimensions": len(vector),
            "embedding": list(vector),
        }
        for fragment, vector in zip(norm.fragments, norm.vectors, strict=True)
        if vector is not None
    ]
    if vectors:
        await connection.execute(insert(fragment_embeddings).on_conflict_do_nothing(), vectors)


class FixtureEmbeddingModel:
    """Las preguntas con el vector guardado en el fixture, sin Ollama. No vectoriza
    documentos: los del corpus ya vienen en el fixture."""

    def __init__(self, fixture: CorpusFixture) -> None:
        self._model = fixture.model
        self._queries = fixture.queries

    @property
    def name(self) -> str:
        return self._model

    async def embed_documents(self, texts: Sequence[str]) -> list[Embedding]:
        msg = "El fixture no vectoriza documentos"
        raise EmbeddingError(msg)

    async def embed_query(self, text: str) -> Embedding:
        vector = self._queries.get(text)
        if vector is None:
            msg = (
                f"La pregunta {text!r} no está en el fixture: cambió el set de evaluación."
                " Regeneralo con inciso.export_fixture."
            )
            raise EmbeddingError(msg)
        return Embedding(self._model, vector)
