import json
import logging
from collections.abc import Sequence

import pytest

from inciso.answering.application.answer_question import (
    MAX_FRAGMENT_CHARS,
    MAX_FRAGMENTS,
    MAX_QUESTION_CHARS,
    NOTICE,
    Answer,
    AnswerQuestion,
    NotFound,
    NotFoundReason,
    QuestionError,
    Source,
)
from inciso.answering.application.language_model import LanguageModelError
from inciso.normativa.application.search_normativa import SearchHit, StoredFragment
from tests.language_fakes import FakeLanguageModel
from tests.search_fakes import URL

pytestmark = pytest.mark.anyio

ARTICLE_9 = StoredFragment(
    1,
    "RG 4291/2018",
    "Artículo 9°",
    None,
    ("CAPÍTULO B",),
    "El pedido del C.A.E. puede hacerse dentro de los CINCO (5) días corridos.",
    URL,
)
ARTICLE_10 = StoredFragment(2, "RG 4291/2018", "Artículo 10", None, (), "Otro texto.", URL)
QUESTION = "¿Cuántos días tengo para pedir el CAE? Soy Juana Pérez, CUIT 27-12345678-9"


class FakeSearch:
    def __init__(self, hits: Sequence[SearchHit]) -> None:
        self._hits = list(hits)
        self.limits: list[int] = []

    async def execute(self, question: str, limit: int) -> list[SearchHit]:
        self.limits.append(limit)
        return self._hits[:limit]


def hits(similarity: float | None = 0.7) -> list[SearchHit]:
    return [SearchHit(ARTICLE_9, 0.03, similarity), SearchHit(ARTICLE_10, 0.02, None)]


def output(
    citations: Sequence[tuple[object, str]] = ((1, "cinco (5) días corridos"),),
    *,
    found: bool = True,
    answer: str = "Cinco días corridos.",
) -> str:
    items = [{"fragment": number, "quote": quote} for number, quote in citations]
    return json.dumps({"found": found, "answer": answer, "citations": items})


def use_case(
    outputs: Sequence[str | LanguageModelError], search_hits: Sequence[SearchHit] | None = None
) -> tuple[AnswerQuestion, FakeSearch, FakeLanguageModel]:
    search = FakeSearch(hits() if search_hits is None else search_hits)
    model = FakeLanguageModel(outputs)
    return AnswerQuestion(search, model, threshold=0.54), search, model


async def test_answers_with_the_sources_taken_from_the_stored_fragment() -> None:
    answer_question, _, _ = use_case([output()])

    result = await answer_question.execute(QUESTION)

    source = Source("RG 4291/2018", "Artículo 9°", None, "CINCO (5) días corridos", URL)
    assert result == Answer("Cinco días corridos.", (source,))
    assert result.notice == NOTICE


async def test_repeated_citations_show_once() -> None:
    quote = (1, "cinco (5) días corridos")
    answer_question, _, _ = use_case([output((quote, quote))])

    result = await answer_question.execute(QUESTION)

    assert isinstance(result, Answer)
    assert len(result.sources) == 1


@pytest.mark.parametrize(
    "citations",
    [
        [(1, "dentro de los diez (10) días")],  # inventada
        [(2, "cinco (5) días corridos")],  # copiada de otro fragmento
        [(3, "cinco (5) días corridos")],  # un fragmento que no recibió
        [(1, "cinco (5) días corridos"), (1, "diez (10) días")],  # una buena y una inventada
        [(1, "")],
        [],
    ],
)
async def test_an_unverified_citation_is_never_shown(citations: list[tuple[int, str]]) -> None:
    answer_question, _, _ = use_case([output(citations)])

    assert await answer_question.execute(QUESTION) == NotFound(NotFoundReason.UNVERIFIED_CITATION)


@pytest.mark.parametrize(
    "raw",
    [
        "Son cinco días.",
        json.dumps({"found": True, "answer": "Cinco días."}),
        json.dumps({"found": "sí", "answer": "Cinco días.", "citations": []}),
        output([(True, "cinco (5) días corridos")]),
        output(answer="x" * 2001),
    ],
)
async def test_an_invalid_output_is_not_found(raw: str) -> None:
    answer_question, _, _ = use_case([raw])

    assert await answer_question.execute(QUESTION) == NotFound(NotFoundReason.INVALID_FORMAT)


@pytest.mark.parametrize(
    "raw",
    [output((), found=False, answer=""), output(answer="  ")],
)
async def test_the_model_can_say_it_found_nothing(raw: str) -> None:
    answer_question, _, _ = use_case([raw])

    assert await answer_question.execute(QUESTION) == NotFound(NotFoundReason.MODEL_FOUND_NOTHING)


@pytest.mark.parametrize(
    "answer", ["Cinco días. Más en https://facturas.example", "Ver www.facturas.example"]
)
async def test_a_link_written_by_the_model_is_not_shown(answer: str) -> None:
    answer_question, _, _ = use_case([output(answer=answer)])

    assert await answer_question.execute(QUESTION) == NotFound(NotFoundReason.LINK_IN_ANSWER)


async def test_a_model_failure_is_not_found() -> None:
    answer_question, _, _ = use_case([LanguageModelError("tardó demasiado")])

    assert await answer_question.execute(QUESTION) == NotFound(NotFoundReason.MODEL_FAILED)


@pytest.mark.parametrize("similarity", [0.53, None])
async def test_without_a_relevant_fragment_the_model_is_not_asked(
    similarity: float | None,
) -> None:
    answer_question, _, model = use_case([], hits(similarity))

    result = await answer_question.execute(QUESTION)

    assert result == NotFound(NotFoundReason.NO_RELEVANT_FRAGMENT)
    assert model.prompts == []


async def test_without_fragments_the_model_is_not_asked() -> None:
    answer_question, _, model = use_case([], [])

    assert await answer_question.execute(QUESTION) == NotFound(NotFoundReason.NO_RELEVANT_FRAGMENT)
    assert model.prompts == []


@pytest.mark.parametrize("question", ["", "   ", "x" * (MAX_QUESTION_CHARS + 1)])
async def test_rejects_an_empty_or_too_long_question(question: str) -> None:
    answer_question, search, _ = use_case([])

    with pytest.raises(QuestionError):
        await answer_question.execute(question)
    assert search.limits == []


async def test_accepts_a_question_of_the_maximum_length() -> None:
    answer_question, _, _ = use_case([output()])

    result = await answer_question.execute("x" * MAX_QUESTION_CHARS)

    assert isinstance(result, Answer)


async def test_asks_for_at_most_the_maximum_fragments() -> None:
    answer_question, search, _ = use_case([output()])

    await answer_question.execute(QUESTION)

    assert search.limits == [MAX_FRAGMENTS]


async def test_cuts_long_fragments_and_verifies_against_the_cut() -> None:
    tail = "frase del final"
    long = StoredFragment(1, "RG 4291/2018", "Artículo 9°", None, (), "a " * 1500 + tail, URL)
    answer_question, _, model = use_case([output([(1, tail)])], [SearchHit(long, 0.03, 0.7)])

    result = await answer_question.execute(QUESTION)

    assert result == NotFound(NotFoundReason.UNVERIFIED_CITATION)
    ((_, user),) = model.prompts
    assert tail not in user
    assert ("a " * (MAX_FRAGMENT_CHARS // 2)).strip() in user


async def test_the_log_of_a_query_does_not_keep_the_question(
    caplog: pytest.LogCaptureFixture,
) -> None:
    answer_question, _, _ = use_case([output()])

    with caplog.at_level(logging.INFO, logger="inciso.answering"):
        await answer_question.execute(QUESTION)

    assert "resultado=respondida" in caplog.text
    for piece in ("Juana", "27-12345678-9", "CAE", "días"):
        assert piece not in caplog.text
