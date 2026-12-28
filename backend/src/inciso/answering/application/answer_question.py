"""Caso de uso: responder una pregunta con citas verificadas, o decir "no encontré".

El modelo propone, el código decide (ADR-0010). Se responde solo si la búsqueda trae un
fragmento parecido a la pregunta, si la salida del modelo tiene el formato pedido y si cada
cita se verifica contra los fragmentos que recibió. Cualquier otra cosa es "no encontré".
"""

import dataclasses
import logging
import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from inciso.answering.application.citations import verified_quote
from inciso.answering.application.language_model import LanguageModel, LanguageModelError
from inciso.answering.application.prompt import SYSTEM, render_context
from inciso.answering.domain.model_answer import (
    ANSWER_SCHEMA,
    AnswerFormatError,
    ModelAnswer,
    parse_model_answer,
)
from inciso.normativa.application.search_normativa import SearchHit, StoredFragment

logger = logging.getLogger("inciso.answering")

# Límites del ADR-0010, para que una consulta no deje la CPU ocupada para todos.
MAX_QUESTION_CHARS = 1000
MAX_FRAGMENTS = 5
MAX_FRAGMENT_CHARS = 2000
MAX_ANSWER_CHARS = 2000

# Parecido mínimo entre la pregunta y el fragmento más parecido de los recuperados, medido
# con el set de evaluación versión 4 (ADR-0017, que revisa el ADR-0012): la pregunta sin
# respuesta más parecida da 0,551 y la siguiente con respuesta, 0,557. Tres preguntas con
# respuesta quedan debajo; check_retrieval falla si una sin respuesta pasa.
DEFAULT_THRESHOLD = 0.554

# Un enlace en el texto del modelo no salió de la base: puede venir de una orden escondida en
# la pregunta o en un fragmento (ADR-0010, principio 3). Los enlaces los pone el código.
_LINK = re.compile(r"https?://|www\.", re.IGNORECASE)

NOTICE = (
    "Respuesta orientativa, armada con fragmentos de la normativa vigente: no reemplaza el "
    "consejo de un contador. Leé el texto citado antes de decidir."
)


class QuestionError(ValueError):
    """La pregunta está vacía o supera el largo permitido."""


class NotFoundReason(StrEnum):
    NO_RELEVANT_FRAGMENT = "sin_fragmento_relevante"
    MODEL_FAILED = "el_modelo_fallo"
    INVALID_FORMAT = "formato_invalido"
    MODEL_FOUND_NOTHING = "el_modelo_no_encontro"
    UNVERIFIED_CITATION = "cita_no_verificada"
    LINK_IN_ANSWER = "enlace_en_la_respuesta"


@dataclass(frozen=True, slots=True)
class Source:
    """Una cita, armada con los datos guardados del fragmento: el modelo solo eligió cuál."""

    norm: str
    provision: str
    annex: str | None
    quote: str
    url: str


@dataclass(frozen=True, slots=True)
class Answer:
    text: str
    sources: tuple[Source, ...]
    notice: str = NOTICE


@dataclass(frozen=True, slots=True)
class NotFound:
    reason: NotFoundReason
    notice: str = NOTICE


class Search(Protocol):
    async def execute(self, question: str, limit: int) -> list[SearchHit]: ...


def validate_question(question: str) -> str:
    """La pregunta sin espacios en los bordes, si cumple los límites (ADR-0012)."""
    question = question.strip()
    if not question:
        msg = "La pregunta está vacía"
        raise QuestionError(msg)
    if len(question) > MAX_QUESTION_CHARS:
        msg = f"La pregunta supera los {MAX_QUESTION_CHARS} caracteres"
        raise QuestionError(msg)
    return question


def max_similarity(hits: Sequence[SearchHit]) -> float:
    """El parecido más alto entre los fragmentos recuperados: lo que se compara con el umbral
    de "no encontré" (ADR-0012)."""
    return max((h.similarity for h in hits if h.similarity is not None), default=0.0)


class AnswerQuestion:
    def __init__(
        self,
        search: Search,
        model: LanguageModel,
        *,
        threshold: float = DEFAULT_THRESHOLD,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self._search = search
        self._model = model
        self._threshold = threshold
        self._clock = clock

    async def execute(self, question: str) -> Answer | NotFound:
        question = validate_question(question)
        started = self._clock()
        hits = await self._search.execute(question, MAX_FRAGMENTS)
        similarity = max_similarity(hits)
        if similarity < self._threshold:
            result: Answer | NotFound = NotFound(NotFoundReason.NO_RELEVANT_FRAGMENT)
        else:
            fragments = [_bounded(hit.fragment) for hit in hits[:MAX_FRAGMENTS]]
            result = await self._answer(question, fragments)
        self._log(question, result, len(hits), similarity, self._clock() - started)
        return result

    async def _answer(
        self, question: str, fragments: Sequence[StoredFragment]
    ) -> Answer | NotFound:
        try:
            raw = await self._model.complete(
                SYSTEM, render_context(question, fragments), schema=ANSWER_SCHEMA
            )
        except LanguageModelError as exc:
            logger.warning("El modelo %s no respondió: %s", self._model.name, exc)
            return NotFound(NotFoundReason.MODEL_FAILED)
        try:
            proposal = parse_model_answer(raw)
        except AnswerFormatError:
            return NotFound(NotFoundReason.INVALID_FORMAT)
        return _decide(proposal, fragments)

    def _log(
        self,
        question: str,
        result: Answer | NotFound,
        fragments: int,
        similarity: float,
        seconds: float,
    ) -> None:
        """Lo que sirve para operar y medir, sin el texto de la pregunta: puede traer datos
        personales (ADR-0010, LLM02)."""
        reason = result.reason.value if isinstance(result, NotFound) else "-"
        logger.info(
            "Consulta: resultado=%s motivo=%s caracteres=%d fragmentos=%d parecido=%.3f "
            "citas=%d modelo=%s segundos=%.1f",
            "respondida" if isinstance(result, Answer) else "no_encontre",
            reason,
            len(question),
            fragments,
            similarity,
            len(result.sources) if isinstance(result, Answer) else 0,
            self._model.name,
            seconds,
        )


def _bounded(fragment: StoredFragment) -> StoredFragment:
    """El fragmento con su texto recortado al máximo del contexto. Las citas se verifican
    contra este mismo recorte: es lo que vio el modelo."""
    return dataclasses.replace(fragment, text=fragment.text[:MAX_FRAGMENT_CHARS])


def _decide(proposal: ModelAnswer, fragments: Sequence[StoredFragment]) -> Answer | NotFound:
    """Lo que se muestra de la propuesta del modelo: todo o nada."""
    problem = _problem_with(proposal)
    if problem is not None:
        return NotFound(problem)
    sources: list[Source] = []
    for citation in proposal.citations:
        quote = verified_quote(citation, fragments)
        if quote is None:
            return NotFound(NotFoundReason.UNVERIFIED_CITATION)
        fragment = fragments[citation.fragment - 1]
        source = Source(
            fragment.norm, fragment.provision, fragment.annex, quote, fragment.source_url
        )
        if source not in sources:
            sources.append(source)
    return Answer(proposal.text, tuple(sources))


def _problem_with(proposal: ModelAnswer) -> NotFoundReason | None:
    """Lo que descarta la propuesta antes de mirar sus citas."""
    if len(proposal.text) > MAX_ANSWER_CHARS:
        return NotFoundReason.INVALID_FORMAT
    if not proposal.found or not proposal.text:
        return NotFoundReason.MODEL_FOUND_NOTHING
    if _LINK.search(proposal.text):
        return NotFoundReason.LINK_IN_ANSWER
    if not proposal.citations:
        return NotFoundReason.UNVERIFIED_CITATION
    return None
