import json
from collections.abc import Sequence

import httpx2
import pytest

from inciso import ask
from inciso.answering.application.answer_question import (
    Answer,
    NotFound,
    NotFoundReason,
    Source,
)
from inciso.config import Settings
from inciso.normativa.application.search_normativa import StoredFragment
from inciso.normativa.domain.embedding import Embedding
from tests.search_fakes import URL, stored

pytestmark = pytest.mark.anyio


class FakeIndex:
    def __init__(self, _: object) -> None:
        pass

    async def semantic(self, query: Embedding, limit: int) -> list[tuple[int, float]]:
        return [(1, 0.8)]

    async def lexical(self, text: str, limit: int) -> list[int]:
        return []

    async def fetch(self, ids: Sequence[int]) -> list[StoredFragment]:
        return [stored(1, "Artículo 9°")]


@pytest.fixture(autouse=True)
def fake_index(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ask, "SqlAlchemyFragmentIndex", FakeIndex)


def ollama(request: httpx2.Request) -> httpx2.Response:
    if request.url.path == "/api/embed":
        return httpx2.Response(200, json={"embeddings": [[0.1, 0.2]]})
    answer = {
        "found": True,
        "answer": "Cinco días.",
        "citations": [{"fragment": 1, "quote": "texto del artículo 9°"}],
    }
    content = json.dumps(answer)
    return httpx2.Response(200, json={"message": {"role": "assistant", "content": content}})


async def test_run_prints_the_answer_with_its_sources(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    code = await ask.run("¿Cuántos días?", settings, transport=httpx2.MockTransport(ollama))

    out = capsys.readouterr().out
    assert code == 0
    assert "Cinco días." in out
    assert '* RG 4291/2018, Artículo 9°: "Texto del Artículo 9°"' in out
    assert URL in out


async def test_run_rejects_an_empty_question(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    assert await ask.run(" ", settings, transport=httpx2.MockTransport(ollama)) == 1
    assert "vacía" in caplog.text


def test_renders_not_found_with_its_reason_and_the_notice() -> None:
    text = ask.render(NotFound(NotFoundReason.NO_RELEVANT_FRAGMENT))

    assert text.startswith("No encontré")
    assert "sin_fragmento_relevante" in text
    assert "orientativa" in text


def test_renders_the_annex_of_a_source() -> None:
    source = Source("RG 1415/2003", "A - EXCEPCIONES", "Anexo I", "Texto.", URL)

    assert "* RG 1415/2003, Anexo I, A - EXCEPCIONES" in ask.render(Answer("Sí.", (source,)))


def test_main_needs_a_question() -> None:
    with pytest.raises(SystemExit):
        ask.main([])
