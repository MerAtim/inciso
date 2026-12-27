"""Puerto del modelo que redacta las respuestas (ADR-0002)."""

from collections.abc import Mapping
from typing import Protocol


class LanguageModelError(Exception):
    """El modelo no pudo responder: no responde, rechaza el pedido o tarda demasiado."""


class LanguageModel(Protocol):
    @property
    def name(self) -> str: ...

    async def complete(self, system: str, user: str, *, schema: Mapping[str, object]) -> str:
        """El texto que devuelve el modelo, pedido con el formato de ese esquema JSON. Que
        lo cumpla se verifica después: el modelo puede no respetarlo."""
        ...
