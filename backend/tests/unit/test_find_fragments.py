import logging

import pytest

from inciso.answering.application.answer_question import MAX_FRAGMENTS, QuestionError
from inciso.answering.application.find_fragments import FindFragments
from inciso.normativa.application.search_normativa import SearchHit
from tests.search_fakes import stored

pytestmark = pytest.mark.anyio

QUESTION = "¿Cuántos días tengo para pedir el CAE? Soy Juana Pérez"


class FakeSearch:
    def __init__(self, similarities: list[float | None]) -> None:
        self._similarities = similarities
        self.calls: list[tuple[str, int]] = []

    async def execute(self, question: str, limit: int) -> list[SearchHit]:
        self.calls.append((question, limit))
        return [
            SearchHit(stored(n, f"Artículo {n}°"), 1 / n, similarity)
            for n, similarity in enumerate(self._similarities[:limit], start=1)
        ]


async def test_returns_the_fragments_in_order_when_one_passes_the_threshold() -> None:
    search = FakeSearch([0.5, 0.6, None])

    fragments = await FindFragments(search).execute(f"  {QUESTION} ")

    assert [f.provision for f in fragments] == ["Artículo 1°", "Artículo 2°", "Artículo 3°"]
    assert search.calls == [(QUESTION, MAX_FRAGMENTS)]


async def test_returns_nothing_below_the_threshold() -> None:
    assert await FindFragments(FakeSearch([0.53, None])).execute(QUESTION) == []


async def test_asks_for_the_requested_count() -> None:
    search = FakeSearch([0.7, 0.6, 0.5])

    fragments = await FindFragments(search).execute(QUESTION, 2)

    assert len(fragments) == 2
    assert search.calls == [(QUESTION, 2)]


@pytest.mark.parametrize("count", [0, MAX_FRAGMENTS + 1])
async def test_rejects_a_count_out_of_range_before_searching(count: int) -> None:
    search = FakeSearch([0.7])

    with pytest.raises(QuestionError, match="de 1 a 5"):
        await FindFragments(search).execute(QUESTION, count)
    assert search.calls == []


@pytest.mark.parametrize("question", ["   ", "x" * 1001])
async def test_rejects_an_invalid_question_before_searching(question: str) -> None:
    search = FakeSearch([0.7])

    with pytest.raises(QuestionError):
        await FindFragments(search).execute(question)
    assert search.calls == []


async def test_the_log_does_not_keep_the_question(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO):
        await FindFragments(FakeSearch([0.7])).execute(QUESTION)

    assert "resultado=encontrada" in caplog.text
    assert "fragmentos=1" in caplog.text
    assert "Juana" not in caplog.text
    assert "CAE" not in caplog.text
