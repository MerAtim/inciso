import argparse
import json
from collections.abc import Sequence
from pathlib import Path

import httpx2
import pytest

from inciso import evaluate_answers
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
    monkeypatch.setattr(evaluate_answers, "SqlAlchemyFragmentIndex", FakeIndex)


def ollama(request: httpx2.Request) -> httpx2.Response:
    if request.url.path == "/api/embed":
        return httpx2.Response(200, json={"embeddings": [[0.1, 0.2]]})
    payload = json.loads(request.content)
    if "IVA" in payload["messages"][1]["content"]:
        answer: dict[str, object] = {"found": False, "answer": "", "citations": []}
    else:
        citation = {"fragment": 1, "quote": "texto del artículo 9°"}
        answer = {"found": True, "answer": "Cinco días.", "citations": [citation]}
    content = json.dumps(answer)
    return httpx2.Response(200, json={"message": {"role": "assistant", "content": content}})


def args(tmp_path: Path, **overrides: object) -> argparse.Namespace:
    questions = tmp_path / "questions.toml"
    questions.write_bytes(QUESTIONS.encode())
    defaults: dict[str, object] = {"questions": questions, "only": None, "details": None}
    return argparse.Namespace(**(defaults | overrides))


async def test_run_prints_the_tables(
    settings: Settings, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = await evaluate_answers.run(
        args(tmp_path), settings, transport=httpx2.MockTransport(ollama)
    )

    out = capsys.readouterr().out
    assert code == 0
    assert "| directa | 1 | 100% | 100% | 100% |  |" in out
    assert "| sin_respuesta | 0 | 0 | 0 | 1 | 0 | 0 |" in out


async def test_run_can_limit_the_questions_and_write_details(
    settings: Settings, tmp_path: Path
) -> None:
    details = tmp_path / "detalle.json"
    namespace = args(tmp_path, only=["fe-001"], details=details)

    await evaluate_answers.run(namespace, settings, transport=httpx2.MockTransport(ollama))

    written = json.loads(details.read_text(encoding="utf-8"))
    assert [(q["id"], q["verdict"]) for q in written] == [("fe-001", "correcta")]


async def test_run_reports_a_failing_search(
    settings: Settings, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    transport = httpx2.MockTransport(lambda _: httpx2.Response(404, json={"error": "no"}))

    assert await evaluate_answers.run(args(tmp_path), settings, transport=transport) == 1
    assert "No se completó la evaluación" in caplog.text


def test_main_rejects_an_unknown_option() -> None:
    with pytest.raises(SystemExit):
        evaluate_answers.main(["--nada"])
