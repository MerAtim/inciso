import argparse
import logging
from collections.abc import Sequence
from pathlib import Path
from typing import ClassVar

import pytest

from inciso import check_retrieval
from inciso.config import Settings
from inciso.evaluation.infrastructure.corpus_fixture import CorpusFixture, to_json
from inciso.normativa.application.search_normativa import StoredFragment
from inciso.normativa.domain.embedding import Embedding
from tests.fixture_fakes import small_fixture
from tests.search_fakes import stored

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


class FakeIndex:
    found: ClassVar[str] = "Artículo 1°"
    similarity: ClassVar[float] = 0.9

    def __init__(self, _: object) -> None:
        pass

    async def semantic(self, query: Embedding, limit: int) -> list[tuple[int, float]]:
        return [(1, FakeIndex.similarity)]

    async def lexical(self, text: str, limit: int) -> list[int]:
        return [1]

    async def fetch(self, ids: Sequence[int]) -> list[StoredFragment]:
        return [stored(1, FakeIndex.found, norm="RG 9400000/2026")]


@pytest.fixture(autouse=True)
def fakes(monkeypatch: pytest.MonkeyPatch) -> list[CorpusFixture]:
    loaded: list[CorpusFixture] = []

    async def load_corpus(engine: object, fixture: CorpusFixture) -> None:
        loaded.append(fixture)

    monkeypatch.setattr(check_retrieval, "load_corpus", load_corpus)
    monkeypatch.setattr(check_retrieval, "SqlAlchemyFragmentIndex", FakeIndex)
    monkeypatch.setattr(FakeIndex, "found", "Artículo 1°")
    monkeypatch.setattr(FakeIndex, "similarity", 0.9)
    return loaded


UNANSWERABLE = """
[[questions]]
id = "s-001"
kind = "sin_respuesta"
question = "¿Cómo se cosechan las zanahorias?"
expected = []
answer = "No está."
"""


def args(
    tmp_path: Path, fixture_text: str | None = None, questions_text: str = QUESTIONS
) -> argparse.Namespace:
    questions = tmp_path / "questions.toml"
    questions.write_bytes(questions_text.encode())
    fixture = tmp_path / "fixture.json"
    if fixture_text is None:
        fixture_text = to_json(small_fixture(), {})
    fixture.write_bytes(fixture_text.encode())
    return argparse.Namespace(questions=questions, fixture=fixture)


async def test_run_passes_above_the_minimum(
    settings: Settings,
    tmp_path: Path,
    fakes: list[CorpusFixture],
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert await check_retrieval.run(args(tmp_path), settings) == 0
    assert fakes == [small_fixture()]
    assert "| hibrida | directa | 1 | 100% | 100% | 1.00 |" in capsys.readouterr().out


async def test_run_fails_below_the_minimum(
    settings: Settings, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    FakeIndex.found = "Artículo 9°"

    assert await check_retrieval.run(args(tmp_path), settings) == 1
    assert "debajo del mínimo" in caplog.text


async def test_run_fails_if_an_unanswerable_question_passes_the_threshold(
    settings: Settings, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """ADR-0017: el umbral tiene que dejar afuera todas las preguntas sin respuesta del set."""
    FakeIndex.similarity = 0.6

    code = await check_retrieval.run(
        args(tmp_path, questions_text=QUESTIONS + UNANSWERABLE), settings
    )

    assert code == 1
    assert "s-001 no tiene respuesta y pasa el umbral" in caplog.text


async def test_run_passes_if_the_unanswerable_question_stays_below(
    settings: Settings, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    FakeIndex.similarity = 0.5
    caplog.set_level(logging.INFO, logger="inciso.check_retrieval")

    code = await check_retrieval.run(
        args(tmp_path, questions_text=QUESTIONS + UNANSWERABLE), settings
    )

    assert code == 0
    assert "Con respuesta, debajo del umbral" in caplog.text
    assert "p-001 (0.500)" in caplog.text


async def test_a_known_passing_question_is_reported_without_failing(
    settings: Settings, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    known = UNANSWERABLE.replace("s-001", "sr-023")
    FakeIndex.similarity = 0.6

    code = await check_retrieval.run(args(tmp_path, questions_text=QUESTIONS + known), settings)

    assert code == 0
    assert "pendientes del #97: sr-023 (0.600)" in caplog.text


async def test_run_fails_if_a_known_passing_question_no_longer_passes(
    settings: Settings, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    known = UNANSWERABLE.replace("s-001", "sr-023")
    FakeIndex.similarity = 0.5

    code = await check_retrieval.run(args(tmp_path, questions_text=QUESTIONS + known), settings)

    assert code == 1
    assert "sr-023 ya no pasa el umbral" in caplog.text


@pytest.mark.parametrize(("similarity", "side"), [(0.6, "pasan"), (0.5, "debajo")])
async def test_held_out_questions_are_reported_only_as_a_group(
    settings: Settings,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    similarity: float,
    side: str,
) -> None:
    """Mostrar cada una permitiría elegir una opción mirando el grupo de validación (#96)."""
    held_out = UNANSWERABLE.replace("sin_respuesta", "sin_respuesta_validacion")
    FakeIndex.similarity = similarity
    caplog.set_level(logging.INFO, logger="inciso.check_retrieval")

    code = await check_retrieval.run(args(tmp_path, questions_text=QUESTIONS + held_out), settings)

    assert code == 0
    assert f"sin_respuesta_validacion: {side} 1" in caplog.text
    assert "s-001" not in caplog.text


async def test_run_reports_a_broken_fixture(
    settings: Settings, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    assert await check_retrieval.run(args(tmp_path, "no es json"), settings) == 1
    assert "No se pudo leer el fixture" in caplog.text


async def test_run_reports_a_question_missing_from_the_fixture(
    settings: Settings, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    fixture = small_fixture()
    other = CorpusFixture(fixture.model, fixture.norms, {"¿Otra?": (1.0, 0.0)})

    assert await check_retrieval.run(args(tmp_path, to_json(other, {})), settings) == 1
    assert "export_fixture" in caplog.text


def test_main_rejects_unknown_options() -> None:
    with pytest.raises(SystemExit):
        check_retrieval.main(["--minimo", "0"])
