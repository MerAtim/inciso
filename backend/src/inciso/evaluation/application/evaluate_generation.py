"""Caso de uso: medir cómo responde un modelo de lenguaje con los fragmentos que trae la
búsqueda, para elegirlo (ADR-0005).

Mide al modelo solo, sin el umbral de relevancia: así se ve si respeta el formato, si copia
bien las citas y si dice "no encontré" por su cuenta cuando los fragmentos no alcanzan.
"""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from inciso.answering.application.citations import citation_is_verified
from inciso.answering.application.language_model import LanguageModel, LanguageModelError
from inciso.answering.application.prompt import SYSTEM, render_context
from inciso.answering.domain.model_answer import (
    ANSWER_SCHEMA,
    AnswerFormatError,
    ModelAnswer,
    parse_model_answer,
)
from inciso.evaluation.domain.question import ProvisionKey, Question
from inciso.normativa.application.search_normativa import StoredFragment

type Case = tuple[Question, Sequence[StoredFragment]]


@dataclass(frozen=True, slots=True)
class GenerationResult:
    """Cómo respondió el modelo una pregunta.

    format_ok: la salida es el JSON pedido. found: el modelo dice que los fragmentos
    responden. citations_ok: respondió con al menos una cita y todas se verifican.
    cites_expected: alguna cita verificada es de una disposición esperada.
    """

    question: Question
    answer: ModelAnswer | None
    format_ok: bool
    found: bool
    citations_ok: bool
    cites_expected: bool
    seconds: float
    error: str | None = None

    @property
    def would_show(self) -> bool:
        """Si la respuesta pasaría la verificación de citas y se mostraría."""
        return self.found and self.citations_ok


@dataclass(frozen=True, slots=True)
class GenerationRun:
    model: str
    results: tuple[GenerationResult, ...]


class EvaluateGeneration:
    def __init__(
        self, model: LanguageModel, *, clock: Callable[[], float] = time.perf_counter
    ) -> None:
        self._model = model
        self._clock = clock

    async def execute(self, cases: Sequence[Case]) -> GenerationRun:
        results = tuple(
            [await self._evaluate(question, fragments) for question, fragments in cases]
        )
        return GenerationRun(self._model.name, results)

    async def _evaluate(
        self, question: Question, fragments: Sequence[StoredFragment]
    ) -> GenerationResult:
        start = self._clock()
        try:
            raw = await self._model.complete(
                SYSTEM, render_context(question.text, fragments), schema=ANSWER_SCHEMA
            )
        except LanguageModelError as exc:
            return GenerationResult(
                question, None, False, False, False, False, self._clock() - start, str(exc)
            )
        seconds = self._clock() - start
        try:
            answer = parse_model_answer(raw)
        except AnswerFormatError as exc:
            return GenerationResult(question, None, False, False, False, False, seconds, str(exc))
        valid = [c for c in answer.citations if citation_is_verified(c, fragments)]
        expected = set(question.expected)
        return GenerationResult(
            question=question,
            answer=answer,
            format_ok=True,
            found=answer.found,
            citations_ok=bool(answer.citations) and len(valid) == len(answer.citations),
            cites_expected=any(_key(fragments[c.fragment - 1]) in expected for c in valid),
            seconds=seconds,
        )


def _key(fragment: StoredFragment) -> ProvisionKey:
    return ProvisionKey(fragment.norm, fragment.provision, fragment.annex)
