import json
from collections.abc import Callable
from itertools import count

import pytest

from inciso.answering.application.language_model import LanguageModelError
from inciso.evaluation.application.evaluate_generation import (
    EvaluateGeneration,
    GenerationResult,
)
from inciso.normativa.application.search_normativa import StoredFragment
from tests.evaluation_fakes import question
from tests.language_fakes import FakeLanguageModel
from tests.search_fakes import stored

pytestmark = pytest.mark.anyio

FRAGMENTS: list[StoredFragment] = [stored(1, "Artículo 9°"), stored(2, "Artículo 3°")]


def answer(found: bool, *citations: tuple[int, str]) -> str:
    return json.dumps(
        {
            "found": found,
            "answer": "Respuesta." if found else "",
            "citations": [{"fragment": n, "quote": q} for n, q in citations],
        }
    )


def clock() -> Callable[[], float]:
    ticks = count()
    return lambda: float(next(ticks))


async def evaluate(*outputs: str | LanguageModelError) -> list[GenerationResult]:
    model = FakeLanguageModel(outputs)
    cases = [(question(f"q{i}", "¿Algo?", "Artículo 9°"), FRAGMENTS) for i in range(len(outputs))]
    run = await EvaluateGeneration(model, clock=clock()).execute(cases)
    assert run.model == "falso"
    return list(run.results)


async def test_a_well_cited_answer_would_be_shown() -> None:
    (result,) = await evaluate(answer(True, (1, "texto del artículo 9°")))

    assert result.format_ok
    assert result.citations_ok
    assert result.cites_expected
    assert result.would_show
    assert result.seconds == 1.0


async def test_one_invented_quote_spoils_the_answer() -> None:
    (result,) = await evaluate(answer(True, (1, "texto del artículo 9°"), (2, "algo que no dice")))

    assert result.found
    assert not result.citations_ok
    assert result.cites_expected  # la cita válida igual cuenta
    assert not result.would_show


async def test_an_answer_without_citations_is_not_shown() -> None:
    (result,) = await evaluate(answer(True))

    assert not result.would_show


async def test_citing_another_provision_does_not_count_as_expected() -> None:
    (result,) = await evaluate(answer(True, (2, "texto del artículo 3°")))

    assert result.would_show
    assert not result.cites_expected


async def test_not_found_is_recorded() -> None:
    (result,) = await evaluate(answer(False))

    assert result.format_ok
    assert not result.found
    assert not result.would_show


async def test_a_broken_output_or_a_failing_model_are_recorded() -> None:
    broken, failing = await evaluate("no es json", LanguageModelError("caído"))

    assert not broken.format_ok
    assert broken.error == "La salida del modelo no es JSON"
    assert not failing.format_ok
    assert failing.error == "caído"
