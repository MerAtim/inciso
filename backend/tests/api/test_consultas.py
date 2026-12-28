import json
import logging
from collections.abc import Sequence

import pytest
from fastapi import FastAPI, status
from fastapi.testclient import TestClient

from inciso.answering.api.limits import QueryLimits
from inciso.answering.api.router import BUSY_RETRY_AFTER_SECONDS, Answerer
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


def make_app(settings: Settings, answer_question: Answerer) -> FastAPI:
    return create_app(
        settings,
        database_probe=FakeProbe(reachable=True),
        model_server_probe=FakeProbe(reachable=True),
        answer_question=answer_question,
    )


def client(settings: Settings, answer_question: Answerer) -> TestClient:
    return TestClient(make_app(settings, answer_question))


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


def test_past_the_rate_limit_it_is_429_with_retry_after(settings: Settings) -> None:
    limited = settings.model_copy(update={"rate_limit_requests": 2})
    answer_question, search = use_case(outputs=(OUTPUT, OUTPUT))

    with client(limited, answer_question) as c:
        first = c.post("/api/consultas", json={"question": QUESTION})
        second = c.post("/api/consultas", json={"question": QUESTION})
        third = c.post("/api/consultas", json={"question": QUESTION})

    assert first.status_code == second.status_code == status.HTTP_200_OK
    assert third.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert third.json() == {"detail": "Demasiadas consultas seguidas"}
    assert 1 <= int(third.headers["Retry-After"]) <= limited.rate_limit_window_seconds
    assert len(search.questions) == 2


def test_an_invalid_question_does_not_use_up_the_rate_limit(settings: Settings) -> None:
    limited = settings.model_copy(update={"rate_limit_requests": 1})
    answer_question, _ = use_case()

    with client(limited, answer_question) as c:
        c.post("/api/consultas", json={"question": ""})
        response = c.post("/api/consultas", json={"question": QUESTION})

    assert response.status_code == status.HTTP_200_OK


def test_with_every_place_taken_it_is_503_with_retry_after(settings: Settings) -> None:
    answer_question, search = use_case()
    app = make_app(settings, answer_question)
    limits: QueryLimits = app.state.query_limits
    limits.concurrency.try_acquire()

    with TestClient(app) as c:
        response = c.post("/api/consultas", json={"question": QUESTION})

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json() == {"detail": "Hay demasiadas consultas en curso"}
    assert response.headers["Retry-After"] == str(BUSY_RETRY_AFTER_SECONDS)
    assert search.questions == []


@pytest.mark.parametrize(
    "answerer",
    [use_case()[0], FailingAnswerer(EmbeddingError("Ollama no responde: ConnectError"))],
    ids=["respondida", "sin_ollama"],
)
def test_a_finished_query_frees_its_place(settings: Settings, answerer: Answerer) -> None:
    app = make_app(settings, answerer)

    with TestClient(app) as c:
        c.post("/api/consultas", json={"question": QUESTION})

    assert app.state.query_limits.concurrency.active == 0


def test_an_unexpected_error_also_frees_its_place(settings: Settings) -> None:
    app = make_app(settings, FailingAnswerer(RuntimeError("inesperado")))

    with TestClient(app, raise_server_exceptions=False) as c:
        response = c.post("/api/consultas", json={"question": QUESTION})

    assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
    assert app.state.query_limits.concurrency.active == 0
