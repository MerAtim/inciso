"""Caso de uso: medir de punta a punta cómo responde Inciso al set de evaluación (ADR-0005).

A diferencia de la comparación de modelos, pasa por el caso de uso completo: la búsqueda,
el umbral, el modelo y la verificación de citas. Mide lo que vería quien pregunta.
"""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from inciso.answering.application.answer_question import Answer, NotFound
from inciso.evaluation.domain.question import ProvisionKey, Question


class Answerer(Protocol):
    async def execute(self, question: str) -> Answer | NotFound: ...


class Verdict(StrEnum):
    """Cómo salió una pregunta. Una pregunta con disposición esperada sale bien si la
    respuesta la cita; una sin ella (sin respuesta en el corpus o trampa pura), si dice
    "no encontré"."""

    CORRECT = "correcta"
    MISSED = "no_encontro"  # tenía respuesta y dijo "no encontré": seguro, pero de más
    OTHER_PROVISION = "cita_otra"  # respondió citando otra disposición
    SHOULD_NOT_ANSWER = "respondio_de_mas"  # respondió algo que el corpus no responde


@dataclass(frozen=True, slots=True)
class AnswerResult:
    question: Question
    result: Answer | NotFound
    seconds: float

    @property
    def answered(self) -> bool:
        return isinstance(self.result, Answer)

    @property
    def cites_expected(self) -> bool:
        if not isinstance(self.result, Answer):
            return False
        expected = set(self.question.expected)
        return any(
            ProvisionKey(s.norm, s.provision, s.annex) in expected for s in self.result.sources
        )

    @property
    def verdict(self) -> Verdict:
        if not self.question.expected:
            return Verdict.SHOULD_NOT_ANSWER if self.answered else Verdict.CORRECT
        if not self.answered:
            return Verdict.MISSED
        return Verdict.CORRECT if self.cites_expected else Verdict.OTHER_PROVISION


class EvaluateAnswers:
    def __init__(
        self, answerer: Answerer, *, clock: Callable[[], float] = time.perf_counter
    ) -> None:
        self._answerer = answerer
        self._clock = clock

    async def execute(self, questions: Sequence[Question]) -> tuple[AnswerResult, ...]:
        results = []
        for question in questions:
            start = self._clock()
            result = await self._answerer.execute(question.text)
            results.append(AnswerResult(question, result, self._clock() - start))
        return tuple(results)
