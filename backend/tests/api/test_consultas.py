import json
import logging
from collections.abc import Sequence

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from inciso.answering.api.router import Answerer
from inciso.answering.application.answer_question import (
    MAX_QUESTION_CHARS,
    NOTICE,
    Answer,
    AnswerQuestion,
    NotFound,
    QuestionError,
)
from inciso.answering.application.language_model import LanguageModelError
from inciso.config import Settings
from inciso.main import create_app
from inciso.normativa.application.embedding_model import EmbeddingError
from inciso.normativa.application.search_normativa import SearchHit, StoredFragment
from tests.fakes import FakeProbe
from tests.language_fakes import FakeLanguageModel
from tests.search_fakes import URL

ARTICLE_9 = StoredFragment(
    1,
    "RG 4291/2018",
    "Artículo 9°",
    None,
    (),
    "El pedido del C.A.E. puede hacerse dentro de los CINCO (5) días corridos.",
    URL,
)
QUESTION = "¿Cuántos días tengo para pedir el CAE? Soy Juana Pérez"
OUTPUT = json.dumps(
    {
        "found": True,
        "answer": "Cinco días corridos.",
        "citations": [{"fragment": 1, "quote": "cinco (5) días corridos"}],
    }
)


class FakeSearch:
    def __init__(self, similarity: float = 0.7) -> None:
        self._similarity = similarity
        self.questions: list[str] = []

    async def execute(self, question: str, limit: int) -> list[SearchHit]:
        self.questions.append(question)
        return [SearchHit(ARTICLE_9, 0.03, self._similarity)]


class FailingAnswerer:
    def __init__(self, error: Exception) -> None:
        self._error = error

    async def execute(self, question: str) -> Answer | NotFound:
        raise self._error


def client(settings: Settings, answer_question: Answerer) -> TestClient:
    app = create_app(
        settings,
        database_probe=FakeProbe(reachable=True),
        model_server_probe=FakeProbe(reachable=True),
        answer_question=answer_question,
    )
    return TestClient(app)


def use_case(
    outputs: Sequence[str | LanguageModelError] = (OUTPUT,), similarity: float = 0.7
) -> tuple[AnswerQuestion, FakeSearch]:
    search = FakeSearch(similarity)
    return AnswerQuestion(search, FakeLanguageModel(outputs)), search


def test_answers_with_the_sources_from_the_norm(settings: Settings) -> None:
    answer_question, _ = use_case()

    with client(settings, answer_question) as c:
        response = c.post("/api/consultas", json={"question": QUESTION})

    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {
        "found": True,
        "answer": "Cinco días corridos.",
        "sources": [
            {
                "norm": "RG 4291/2018",
                "provision": "Artículo 9°",
                "annex": None,
                "quote": "CINCO (5) días corridos",
                "url": URL,
            }
        ],
        "reason": None,
        "notice": NOTICE,
    }


def test_says_not_found_with_its_reason(settings: Settings) -> None:
    answer_question, _ = use_case(outputs=(), similarity=0.3)

    with client(settings, answer_question) as c:
        response = c.post("/api/consultas", json={"question": QUESTION})

    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {
        "found": False,
        "answer": None,
        "sources": [],
        "reason": "sin_fragmento_relevante",
        "notice": NOTICE,
    }


@pytest.mark.parametrize(
    "body",
    [
        {"question": ""},
        {"question": "   "},
        {"question": "x" * (MAX_QUESTION_CHARS + 1)},
        {"pregunta": QUESTION},
        {"question": 3},
    ],
)
def test_rejects_an_invalid_question_before_searching(
    settings: Settings, body: dict[str, object]
) -> None:
    answer_question, search = use_case()

    with client(settings, answer_question) as c:
        response = c.post("/api/consultas", json=body)

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert search.questions == []


def test_accepts_a_question_of_the_maximum_length(settings: Settings) -> None:
    answer_question, search = use_case()

    with client(settings, answer_question) as c:
        response = c.post("/api/consultas", json={"question": " " + "x" * MAX_QUESTION_CHARS})

    assert response.status_code == status.HTTP_200_OK
    assert search.questions == ["x" * MAX_QUESTION_CHARS]


def test_a_question_the_use_case_rejects_is_422(settings: Settings) -> None:
    answerer = FailingAnswerer(QuestionError("La pregunta está vacía"))

    with client(settings, answerer) as c:
        response = c.post("/api/consultas", json={"question": QUESTION})

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert response.json() == {"detail": "La pregunta está vacía"}


def test_without_the_model_server_it_is_503(settings: Settings) -> None:
    answerer = FailingAnswerer(EmbeddingError("Ollama no responde: ConnectError"))

    with client(settings, answerer) as c:
        response = c.post("/api/consultas", json={"question": QUESTION})

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json() == {"detail": "El servidor de modelos no está disponible"}


def test_the_logs_of_a_query_do_not_keep_the_question(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    answer_question, _ = use_case()

    with caplog.at_level(logging.DEBUG), client(settings, answer_question) as c:
        c.post("/api/consultas", json={"question": QUESTION})

    assert "resultado=respondida" in caplog.text
    assert "Juana" not in caplog.text
    assert "CAE" not in caplog.text
