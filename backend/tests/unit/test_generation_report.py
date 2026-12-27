from inciso.answering.domain.model_answer import Citation, ModelAnswer
from inciso.evaluation.application.evaluate_generation import GenerationResult, GenerationRun
from inciso.evaluation.domain.question import Question
from inciso.evaluation.infrastructure.generation_report import (
    generation_details,
    generation_table,
)
from tests.evaluation_fakes import question

DIRECT = question("fe-1", "¿Algo?", "Artículo 9°")
UNANSWERABLE = question("sr-1", "¿Nada?")
SHOWN = ModelAnswer(True, "Sí.", (Citation(1, "frase"),))


def _result(
    found: bool, citations_ok: bool, *, cites: bool = False, q: Question = DIRECT
) -> GenerationResult:
    answer = SHOWN if found else ModelAnswer(False, "", ())
    return GenerationResult(q, answer, True, found, citations_ok, cites, 10.0)


RUN = GenerationRun(
    "modelo-a",
    (
        _result(True, True, cites=True),
        _result(True, False),
        GenerationResult(DIRECT, None, False, False, False, False, 40.0, "no es JSON"),
        _result(False, False, q=UNANSWERABLE),
    ),
)


def test_the_table_has_a_row_per_kind() -> None:
    table = generation_table([RUN])

    assert "| modelo-a | directa | 3 | 67% | 67% | 50% | 33% | 33% | 20.0 |" in table
    assert "| modelo-a | sin_respuesta | 1 | 100% | 0% |  |  | 0% | 10.0 |" in table


def test_the_details_keep_each_answer_and_error() -> None:
    first, _, broken, _ = generation_details(RUN)

    assert first["citations"] == [{"fragment": 1, "quote": "frase"}]
    assert first["answer"] == "Sí."
    assert broken["answer"] is None
    assert broken["error"] == "no es JSON"
