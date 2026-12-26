"""Caso de uso: descargar, dividir y guardar el corpus, sin duplicar lo que ya está guardado."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from inciso.normativa.application.download_corpus import NormSource, NormSourceError
from inciso.normativa.domain.fragment import (
    DEFAULT_MAX_CHARS,
    Fragment,
    Provision,
    build_fragments,
    fragments_sha256,
)
from inciso.normativa.domain.norm import DownloadedNorm, NormReference


class ProvisionParser(Protocol):
    """Puerto: lee la estructura (artículos, incisos, anexos) de una norma descargada."""

    def parse(self, norm: DownloadedNorm) -> list[Provision]: ...


@dataclass(frozen=True, slots=True)
class ParsedNorm:
    norm: DownloadedNorm
    fragments: tuple[Fragment, ...]

    @property
    def fragments_sha256(self) -> str:
        return fragments_sha256(self.fragments)


class IngestOutcome(StrEnum):
    NEW = "nueva"
    UPDATED = "actualizada"
    UNCHANGED = "sin cambios"


@dataclass(frozen=True, slots=True)
class IngestResult:
    short_name: str
    outcome: IngestOutcome
    fragments: int


class NormRepository(Protocol):
    """Puerto: guarda las normas con sus fragmentos, todas juntas o ninguna."""

    async def save(self, norms: Sequence[ParsedNorm]) -> list[IngestResult]: ...


class IngestCorpus:
    def __init__(
        self,
        source: NormSource,
        parser: ProvisionParser,
        repository: NormRepository,
        *,
        max_chars: int = DEFAULT_MAX_CHARS,
    ) -> None:
        self._source = source
        self._parser = parser
        self._repository = repository
        self._max_chars = max_chars

    async def execute(self, references: Sequence[NormReference]) -> list[IngestResult]:
        if not references:
            msg = "El corpus está vacío"
            raise NormSourceError(msg)
        # Todo se obtiene y se divide antes de escribir: un error en la última norma no deja
        # la base con unas normas nuevas y otras viejas.
        parsed = [await self._parse(reference) for reference in references]
        return await self._repository.save(parsed)

    async def _parse(self, reference: NormReference) -> ParsedNorm:
        norm = await self._source.fetch(reference)
        fragments = build_fragments(reference, self._parser.parse(norm), max_chars=self._max_chars)
        if not fragments:
            # Una norma sin fragmentos es casi seguro un cambio de formato en la fuente.
            msg = f"{reference.short_name}: no se encontró ningún artículo en el texto"
            raise NormSourceError(msg)
        return ParsedNorm(norm=norm, fragments=tuple(fragments))
