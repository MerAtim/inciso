"""Un modelo de lenguaje falso para los tests."""

from collections.abc import Mapping, Sequence

from inciso.answering.application.language_model import LanguageModelError


class FakeLanguageModel:
    """Devuelve las salidas en orden; una excepción en la lista se lanza en su turno."""

    def __init__(self, outputs: Sequence[str | LanguageModelError], name: str = "falso") -> None:
        self._outputs = list(outputs)
        self._name = name
        self.prompts: list[tuple[str, str]] = []

    @property
    def name(self) -> str:
        return self._name

    async def complete(self, system: str, user: str, *, schema: Mapping[str, object]) -> str:
        self.prompts.append((system, user))
        output = self._outputs.pop(0)
        if isinstance(output, LanguageModelError):
            raise output
        return output
