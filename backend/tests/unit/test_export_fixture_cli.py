import argparse
import json
from dataclasses import replace
from pathlib import Path

import httpx2
import pytest

from inciso import export_fixture
from inciso.config import Settings
from inciso.evaluation.infrastructure.corpus_fixture import FixtureNorm, from_json
from tests.fixture_fakes import small_fixture

pytestmark = pytest.mark.anyio

QUESTIONS = """
version = 2

[[questions]]
id = "p-001"
kind = "directa"
question = "¿Cómo se cosechan las zanahorias?"
expected = [{ norm = "RG 9400000/2026", provision = "Artículo 1°" }]
answer = "A mano."
"""


def args(tmp_path: Path) -> argparse.Namespace:
    questions = tmp_path / "questions.toml"
    questions.write_bytes(QUESTIONS.encode())
    return argparse.Namespace(questions=questions, output=tmp_path / "fixture.json")


def exporting(monkeypatch: pytest.MonkeyPatch, corpus: tuple[FixtureNorm, ...]) -> None:
    async def export_corpus(engine: object, model: str) -> tuple[FixtureNorm, ...]:
        return corpus

    monkeypatch.setattr(export_fixture, "export_corpus", export_corpus)


def ollama(request: httpx2.Request) -> httpx2.Response:
    assert json.loads(request.content)["input"]
    return httpx2.Response(200, json={"embeddings": [[0.5, 0.5]]})


async def test_run_writes_the_corpus_and_the_question_vectors(
    settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    exporting(monkeypatch, small_fixture().norms)
    namespace = args(tmp_path)

    code = await export_fixture.run(namespace, settings, transport=httpx2.MockTransport(ollama))

    assert code == 0
    written = from_json(namespace.output.read_text(encoding="utf-8"))
    assert written.model == settings.embedding_model
    assert written.norms == small_fixture().norms
    assert written.queries == {"¿Cómo se cosechan las zanahorias?": (0.5, 0.5)}
    assert b"\r\n" not in namespace.output.read_bytes()


async def test_run_needs_an_ingested_corpus(
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    exporting(monkeypatch, ())

    assert await export_fixture.run(args(tmp_path), settings) == 1
    assert "inciso.ingest_corpus" in caplog.text


async def test_run_needs_every_in_force_vector(
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    norm = small_fixture().norms[0]
    exporting(monkeypatch, (replace(norm, vectors=(None, None)),))

    assert await export_fixture.run(args(tmp_path), settings) == 1
    assert "1 fragmentos vigentes sin vector" in caplog.text


async def test_run_reports_a_failing_model(
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    exporting(monkeypatch, small_fixture().norms)
    transport = httpx2.MockTransport(lambda _: httpx2.Response(404, json={"error": "no"}))
    namespace = args(tmp_path)

    assert await export_fixture.run(namespace, settings, transport=transport) == 1
    assert "No se vectorizaron las preguntas" in caplog.text
    assert not namespace.output.exists()


def test_main_rejects_unknown_options() -> None:
    with pytest.raises(SystemExit):
        export_fixture.main(["--model", "otro"])
