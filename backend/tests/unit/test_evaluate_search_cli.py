import argparse
import json
from collections.abc import Sequence
from pathlib import Path

import httpx2
import pytest

from inciso import evaluate_search
from inciso.config import Settings
from inciso.normativa.application.search_normativa import StoredFragment
from inciso.normativa.domain.embedding import Embedding
from tests.search_fakes import stored

pytestmark = pytest.mark.anyio

QUESTIONS = """
version = 2

[[questions]]
id = "fe-001"
kind = "directa"
question = "¿Quién emite factura C?"
expected = [{ norm = "RG 4291/2018", provision = "Artículo 3°" }]
answer = "Los monotributistas."
"""


class FakeIndex:
    def __init__(self, _: object) -> None:
        pass

    async def semantic(self, query: Embedding, limit: int) -> list[tuple[int, float]]:
        return [(1, 0.8), (3, 0.7)]

    async def lexical(self, text: str, limit: int) -> list[int]:
        return [3]

    async def fetch(self, ids: Sequence[int]) -> list[StoredFragment]:
        return [stored(i, f"Artículo {i}°") for i in ids]


@pytest.fixture(autouse=True)
def fake_index(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(evaluate_search, "SqlAlchemyFragmentIndex", FakeIndex)


def ollama(_: httpx2.Request) -> httpx2.Response:
    return httpx2.Response(200, json={"embeddings": [[0.1, 0.2]]})


def args(tmp_path: Path, **overrides: object) -> argparse.Namespace:
    questions = tmp_path / "questions.toml"
    questions.write_bytes(QUESTIONS.encode())
    defaults: dict[str, object] = {"mode": None, "k": 5, "details": None, "questions": questions}
    return argparse.Namespace(**(defaults | overrides))


async def test_run_measures_every_mode(
    settings: Settings, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = await evaluate_search.run(
        args(tmp_path), settings, transport=httpx2.MockTransport(ollama)
    )

    table = capsys.readouterr().out
    assert code == 0
    assert "| hibrida | directa | 1 | 100% |" in table  # el 3 salió en las dos búsquedas
    assert "| vectores | directa | 1 | 0% | 100% | 0.50 |" in table
    assert "| texto | directa | 1 | 100% |" in table


async def test_run_writes_the_details_of_one_mode(settings: Settings, tmp_path: Path) -> None:
    details = tmp_path / "detalle.json"
    namespace = args(tmp_path, mode=["texto"], details=details)

    await evaluate_search.run(namespace, settings, transport=httpx2.MockTransport(ollama))

    written = json.loads(details.read_text(encoding="utf-8"))
    assert list(written) == ["texto"]
    assert written["texto"][0]["first_hit"] == 1


async def test_run_reports_a_failing_model(
    settings: Settings, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    transport = httpx2.MockTransport(lambda _: httpx2.Response(404, json={"error": "no"}))

    assert await evaluate_search.run(args(tmp_path), settings, transport=transport) == 1
    assert "No se completó la medición" in caplog.text


def test_main_rejects_an_unknown_mode() -> None:
    with pytest.raises(SystemExit):
        evaluate_search.main(["--mode", "magia"])
