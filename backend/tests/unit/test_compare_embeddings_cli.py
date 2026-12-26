import argparse
import json
from pathlib import Path

import httpx2
import pytest

from inciso import compare_embeddings
from inciso.config import Settings
from inciso.evaluation.application.evaluate_retrieval import RetrievalRun, text_only
from inciso.normativa.domain.fragment import Fragment
from inciso.normativa.infrastructure.corpus_manifest import load_manifest
from tests.evaluation_fakes import EVALUATION_SET, FakeEmbeddingModel, fragment, question
from tests.ingest_fakes import FakeParser, FakeSource

pytestmark = pytest.mark.anyio

FRAGMENTS = [fragment("Artículo 1°", "letra C"), fragment("Artículo 2°", "tamaño", position=1)]
QUESTIONS = [
    question("fe-001", "¿qué letra?", "Artículo 1°"),
    question("fe-002", "¿qué medidas?", "Artículo 2°"),
    question("sr-001", "¿ganancias?"),
]
VECTORS = {
    "letra C": (1.0, 0.0),
    "tamaño": (0.0, 1.0),
    "¿qué letra?": (1.0, 0.1),
    "¿qué medidas?": (0.9, 0.2),
    "¿ganancias?": (0.5, 0.5),
}


async def _runs() -> list[RetrievalRun]:
    model = FakeEmbeddingModel(VECTORS, name="modelo-a")
    return await compare_embeddings.compare([model], FRAGMENTS, QUESTIONS, document_text=text_only)


async def test_report_has_a_row_per_kind_and_the_times() -> None:
    table = compare_embeddings.report(await _runs(), k=1)

    assert "| Modelo | Tipo | Preguntas | Acierto @1 | Acierto @1 | MRR |" in table
    assert "| modelo-a | directa | 2 | 50% | 50% | 0.75 |" in table
    assert "| modelo-a | sin_respuesta | 1 |  |  |  |" in table
    assert "| Modelo | Vectores del corpus (s) | Preguntas (s) |" in table
    assert table.count("| modelo-a |") == 3  # directa, sin_respuesta y tiempos


async def test_details_list_every_question_with_its_rank() -> None:
    [detail] = compare_embeddings.details(await _runs(), k=1).values()

    assert [d["id"] for d in detail] == ["fe-001", "fe-002", "sr-001"]
    # El ranking guarda más puestos que k: la segunda respuesta aparece, aunque fuera de @1.
    assert [d["first_hit"] for d in detail] == [1, 2, None]
    assert detail[1]["found"] == [
        {"norm": "RG 4291/2018", "provision": "Artículo 1°", "annex": None}
    ]


async def test_load_fragments_divides_every_norm_of_the_corpus() -> None:
    fragments = await compare_embeddings.load_fragments(FakeSource(), FakeParser())

    assert {f.norm.short_name for f in fragments} == {r.short_name for r in load_manifest()}


def _args(tmp_path: Path, **overrides: object) -> argparse.Namespace:
    values: dict[str, object] = {
        "model": ["bge-m3"],
        "from_dir": tmp_path,
        "questions": EVALUATION_SET,
        "k": 5,
        "no_headings": True,
        "details": tmp_path / "detalle.json",
    }
    return argparse.Namespace(**(values | overrides))


async def test_run_fails_without_a_downloaded_corpus(
    settings: Settings, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    assert await compare_embeddings.run(_args(tmp_path), settings) == 1
    assert "No se pudo leer el corpus" in caplog.text


async def test_run_prints_the_table_and_saves_the_details(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    async def fake_load(_: object) -> list[Fragment]:
        return [fragment("Artículo 6°", "CAE")]

    def ollama(request: httpx2.Request) -> httpx2.Response:
        count = len(json.loads(request.content)["input"])
        return httpx2.Response(200, json={"embeddings": [[0.5, 0.5]] * count})

    monkeypatch.setattr(compare_embeddings, "load_fragments", fake_load)
    args = _args(tmp_path)

    code = await compare_embeddings.run(args, settings, transport=httpx2.MockTransport(ollama))

    assert code == 0
    assert "| bge-m3 | directa |" in capsys.readouterr().out
    assert "bge-m3" in json.loads(args.details.read_text(encoding="utf-8"))


async def test_run_reports_a_failing_model(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def fake_load(_: object) -> list[Fragment]:
        return [fragment("Artículo 6°", "CAE")]

    monkeypatch.setattr(compare_embeddings, "load_fragments", fake_load)
    transport = httpx2.MockTransport(lambda _: httpx2.Response(404, json={"error": "not found"}))

    code = await compare_embeddings.run(_args(tmp_path), settings, transport=transport)

    assert code == 1
    assert "No se completó la comparación" in caplog.text


def test_main_requires_a_model() -> None:
    with pytest.raises(SystemExit):
        compare_embeddings.main([])
