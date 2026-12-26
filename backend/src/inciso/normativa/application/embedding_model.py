"""Puerto del modelo que convierte textos en vectores."""

from collections.abc import Sequence
from typing import Protocol

from inciso.normativa.domain.embedding import Embedding


class EmbeddingError(Exception):
    """El modelo no pudo calcular los vectores: no responde, rechaza el pedido o devuelve
    algo que no es un vector válido."""


class EmbeddingModel(Protocol):
    """Calcula vectores con un modelo fijo.

    Documentos y preguntas van por métodos distintos porque varios modelos esperan un
    prefijo diferente para cada uno; sin él, la búsqueda empeora.
    """

    @property
    def name(self) -> str: ...

    async def embed_documents(self, texts: Sequence[str]) -> list[Embedding]:
        """Un vector por texto, en el mismo orden, todos con las mismas dimensiones."""
        ...

    async def embed_query(self, text: str) -> Embedding: ...
