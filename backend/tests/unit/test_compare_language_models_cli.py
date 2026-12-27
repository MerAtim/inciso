import argparse
import json
from collections.abc import Sequence
from pathlib import Path

import httpx2
import pytest

from inciso import compare_language_models
from inciso.config import Settings
from inciso.normativa.application.search_normativa import StoredFragment
from inciso.normativa.domain.embedding import Embedding
from tests.search_fakes import stored

pytestmark = pytest.mark.anyio

QUESTIONS = """
version = 3

[[questions]]
id = "fe-001"
kind = "directa"
question = "¿Cuántos días tengo?"
expected = [{ norm = "RG 4291/2018", provision = "Artículo 9°" }]
answer = "Cinco."

[[questions]]
id = "sr-001"
kind = "sin_respuesta"
question = "¿Y el IVA del pan?"
expected = []
answer = "Fuera del corpus."
"""

ANSWER = {
    "found": True,
    "answer": "Cinco días.",
    "citations": [{"fragment": 1, "quote": "texto del artículo 9°"}],
}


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
    monkeypatch.setattr(compare_language_models, "SqlAlchemyFragmentIndex", FakeIndex)


def ollama(request: httpx2.Request) -> httpx2.Response:
    if request.url.path == "/api/embed":
        return httpx2.Response(200, json={"embeddings": [[0.1, 0.2]]})
    payload = json.loads(request.content)
    found = "IVA" not in payload["messages"][1]["content"]
    content = json.dumps(ANSWER if found else {"found": False, "answer": "", "citations": []})
    return httpx2.Response(200, json={"message": {"role": "assistant", "content": content}})


def args(tmp_path: Path, **overrides: object) -> argparse.Namespace:
    questions = tmp_path / "questions.toml"
    questions.write_bytes(QUESTIONS.encode())
    defaults: dict[str, object] = {
        "model": ["modelo-a"],
        "questions": questions,
        "only": None,
        "details": None,
    }
    return argparse.Namespace(**(defaults | overrides))


async def test_run_compares_each_model_with_the_same_fragments(
    settings: Settings, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    namespace = args(tmp_path, model=["modelo-a", "modelo-b"])

    code = await compare_language_models.run(
        namespace, settings, transport=httpx2.MockTransport(ollama)
    )

    table = capsys.readouterr().out
    assert code == 0
    assert "| modelo-a | directa | 1 | 100% | 100% | 100% | 100% | 100% |" in table
    assert "| modelo-b | sin_respuesta | 1 | 100% | 0% |  |  | 0% |" in table


async def test_run_can_limit_the_questions_and_write_details(
    settings: Settings, tmp_path: Path
) -> None:
    details = tmp_path / "detalle.json"
    namespace = args(tmp_path, only=["sr-001"], details=details)

    await compare_language_models.run(namespace, settings, transport=httpx2.MockTransport(ollama))

    written = json.loads(details.read_text(encoding="utf-8"))
    assert [q["id"] for q in written["modelo-a"]] == ["sr-001"]


async def test_run_reports_a_failing_search(
    settings: Settings, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    transport = httpx2.MockTransport(lambda _: httpx2.Response(404, json={"error": "no"}))

    assert await compare_language_models.run(args(tmp_path), settings, transport=transport) == 1
    assert "No se completó la búsqueda" in caplog.text


def test_main_needs_a_model() -> None:
    with pytest.raises(SystemExit):
        compare_language_models.main([])
