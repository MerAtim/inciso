"""Caso de uso: descargar el texto actualizado de cada norma del corpus."""

from collections.abc import Sequence
from typing import Protocol

from inciso.normativa.domain.norm import DownloadedNorm, NormReference


class NormSourceError(Exception):
    """La fuente no entregó una norma válida. El mensaje dice cuál y por qué."""


class NormSource(Protocol):
    """Puerto: obtiene el texto actualizado de una norma."""

    async def fetch(self, reference: NormReference) -> DownloadedNorm: ...


class NormStore(Protocol):
    """Puerto: guarda las normas descargadas junto con su índice."""

    async def save(self, norms: Sequence[DownloadedNorm]) -> None: ...


class DownloadCorpus:
    def __init__(self, source: NormSource, store: NormStore) -> None:
        self._source = source
        self._store = store

    async def execute(self, references: Sequence[NormReference]) -> list[DownloadedNorm]:
        if not references:
            msg = "El corpus está vacío"
            raise NormSourceError(msg)
        portal_ids = [reference.portal_id for reference in references]
        if len(set(portal_ids)) != len(portal_ids):
            msg = "El corpus repite una norma"
            raise NormSourceError(msg)
        # Todo o nada: se guarda solo si todas las normas llegaron bien, para que el corpus
        # en disco nunca mezcle una descarga nueva con restos de una anterior.
        norms = [await self._source.fetch(reference) for reference in references]
        await self._store.save(norms)
        return norms
