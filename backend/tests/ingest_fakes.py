"""Implementaciones en memoria de los puertos de la ingesta."""

from collections.abc import Sequence
from datetime import UTC, datetime

from inciso.normativa.application.download_corpus import NormSourceError
from inciso.normativa.application.ingest_corpus import IngestOutcome, IngestResult, ParsedNorm
from inciso.normativa.domain.fragment import Paragraph, Provision
from inciso.normativa.domain.norm import DownloadedNorm, NormReference


def downloaded(reference: NormReference, text: str = "texto") -> DownloadedNorm:
    return DownloadedNorm(
        reference=reference,
        source_url=f"https://example.test/{reference.portal_id}",
        retrieved_at=datetime(2026, 12, 25, tzinfo=UTC),
        content=text.encode(),
        text=text,
        last_amendment=None,
    )


class FakeSource:
    def __init__(self, *, failing: NormReference | None = None) -> None:
        self.failing = failing
        self.fetched: list[NormReference] = []

    async def fetch(self, reference: NormReference) -> DownloadedNorm:
        if self.failing is not None and reference.portal_id == self.failing.portal_id:
            msg = f"{reference.short_name}: falla simulada"
            raise NormSourceError(msg)
        self.fetched.append(reference)
        return downloaded(reference)


class FakeParser:
    """Un artículo por norma, o ninguno para las normas indicadas."""

    def __init__(self, *, empty: NormReference | None = None) -> None:
        self.empty = empty

    def parse(self, norm: DownloadedNorm) -> list[Provision]:
        if norm.reference == self.empty:
            return []
        paragraph = Paragraph(text=f"ARTÍCULO 1°.- {norm.reference.short_name}")
        return [Provision(label="Artículo 1°", headings=(), paragraphs=(paragraph,))]


class FakeRepository:
    def __init__(self) -> None:
        self.saved: list[Sequence[ParsedNorm]] = []

    async def save(self, norms: Sequence[ParsedNorm]) -> list[IngestResult]:
        self.saved.append(norms)
        return [
            IngestResult(n.norm.reference.short_name, IngestOutcome.NEW, len(n.fragments))
            for n in norms
        ]
