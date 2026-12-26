"""Caso de uso: medir la búsqueda de la normativa tal como la usa la aplicación, contra la
base, con el set de evaluación."""

from collections.abc import Sequence
from typing import Protocol

from inciso.evaluation.domain.metrics import QuestionResult
from inciso.evaluation.domain.question import ProvisionKey, Question
from inciso.normativa.application.search_normativa import SearchHit

DEFAULT_DEPTH = 10
# Un artículo dividido ocupa varios fragmentos: se piden de más para llenar los puestos
# después de agruparlos por disposición.
FRAGMENTS_PER_PROVISION = 3


class Search(Protocol):
    async def execute(self, question: str, limit: int) -> list[SearchHit]: ...


class EvaluateSearch:
    def __init__(self, search: Search, *, depth: int = DEFAULT_DEPTH) -> None:
        self._search = search
        self._depth = depth

    async def execute(self, questions: Sequence[Question]) -> tuple[QuestionResult, ...]:
        return tuple([await self._evaluate(question) for question in questions])

    async def _evaluate(self, question: Question) -> QuestionResult:
        hits = await self._search.execute(question.text, self._depth * FRAGMENTS_PER_PROVISION)
        # Cada disposición cuenta una vez, en el puesto de su mejor fragmento.
        ranking = tuple(dict.fromkeys(_key(hit) for hit in hits))[: self._depth]
        return QuestionResult(question, ranking, _top_score(hits))


def _key(hit: SearchHit) -> ProvisionKey:
    fragment = hit.fragment
    return ProvisionKey(fragment.norm, fragment.provision, fragment.annex)


def _top_score(hits: Sequence[SearchHit]) -> float:
    """El parecido de vectores del primero, que se compara entre preguntas; si salió solo
    por sus palabras, no hay parecido y queda en 0."""
    if not hits:
        return 0.0
    similarity = hits[0].similarity
    return 0.0 if similarity is None else similarity
