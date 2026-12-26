"""Caso de uso: calcular los vectores de los fragmentos que todavía no los tienen."""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import batched
from typing import Protocol

from inciso.normativa.application.embedding_model import EmbeddingModel
from inciso.normativa.domain.embedding import Embedding
from inciso.normativa.domain.fragment import embedding_text

# Cada tanda se guarda apenas se calcula: si falla la última, las anteriores ya quedaron.
DEFAULT_CHUNK_SIZE = 64


@dataclass(frozen=True, slots=True)
class PendingFragment:
    id: int
    headings: tuple[str, ...]
    text: str


class EmbeddingStore(Protocol):
    """Puerto: los vectores guardados de cada fragmento, por modelo."""

    async def pending(self, model: str) -> list[PendingFragment]:
        """Fragmentos vigentes sin vector de ese modelo. Los derogados no se buscan, así
        que no se vectorizan."""
        ...

    async def save(self, vectors: Sequence[tuple[int, Embedding]]) -> None: ...


class EmbedCorpus:
    def __init__(
        self,
        model: EmbeddingModel,
        store: EmbeddingStore,
        *,
        chunk_size: int = DEFAULT_CHUNK_SIZE,
    ) -> None:
        if chunk_size < 1:
            msg = "El tamaño de la tanda tiene que ser al menos 1"
            raise ValueError(msg)
        self._model = model
        self._store = store
        self._chunk_size = chunk_size

    async def execute(self) -> int:
        """Cantidad de fragmentos que recibieron vector."""
        pending = await self._store.pending(self._model.name)
        for chunk in batched(pending, self._chunk_size, strict=False):
            texts = [embedding_text(fragment.headings, fragment.text) for fragment in chunk]
            embeddings = await self._model.embed_documents(texts)
            await self._store.save([(f.id, e) for f, e in zip(chunk, embeddings, strict=True)])
        return len(pending)
