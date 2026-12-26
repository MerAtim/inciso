import itertools

import pytest

from inciso.evaluation.application.evaluate_retrieval import (
    EvaluateRetrieval,
    cosine,
    text_only,
    with_headings,
)
from inciso.normativa.domain.embedding import Embedding
from tests.evaluation_fakes import FakeEmbeddingModel, fragment, key, question

pytestmark = pytest.mark.anyio

FRAGMENTS = [
    fragment("Artículo 1°", "letra C", position=0),
    fragment("Artículo 2°", "tamaño primera parte", position=1),
    fragment("Artículo 2°", "tamaño segunda parte", position=2),
    fragment("Artículo 3°", "remitos", position=3),
]
VECTORS = {
    "letra C": (1.0, 0.0, 0.0),
    "tamaño primera parte": (0.0, 1.0, 0.0),
    "tamaño segunda parte": (0.1, 0.9, 0.0),
    "remitos": (0.0, 0.0, 1.0),
    "¿qué letra?": (0.9, 0.1, 0.0),
    "¿qué medidas?": (0.2, 1.0, 0.0),
}


def _evaluate(*, depth: int = 10) -> EvaluateRetrieval:
    ticks = itertools.count(step=2.5)
    return EvaluateRetrieval(
        FakeEmbeddingModel(VECTORS),
        document_text=text_only,
        depth=depth,
        clock=lambda: next(ticks),
    )


async def test_ranks_provisions_by_their_best_fragment() -> None:
    run = await _evaluate().execute(FRAGMENTS, [question("q1", "¿qué medidas?", "Artículo 2°")])

    [result] = run.results
    assert result.ranking == (key("Artículo 2°"), key("Artículo 1°"), key("Artículo 3°"))
    assert result.first_hit == 1
    query, best = (Embedding("m", VECTORS[t]) for t in ("¿qué medidas?", "tamaño segunda parte"))
    assert result.top_score == pytest.approx(cosine(query, best))


async def test_keeps_only_the_first_provisions_up_to_the_depth() -> None:
    run = await _evaluate(depth=1).execute(
        FRAGMENTS, [question("q1", "¿qué letra?", "Artículo 1°")]
    )

    assert run.results[0].ranking == (key("Artículo 1°"),)


async def test_reports_the_model_and_the_time_of_each_step() -> None:
    run = await _evaluate().execute(FRAGMENTS, [question("q1", "¿qué letra?")])

    assert run.model == "falso"
    assert (run.documents_seconds, run.queries_seconds) == (2.5, 2.5)


async def test_no_fragments_gives_an_empty_ranking() -> None:
    run = await _evaluate().execute([], [question("q1", "¿qué letra?")])

    assert run.results[0].ranking == ()
    assert run.results[0].top_score == 0.0


async def test_documents_include_their_headings_by_default() -> None:
    model = FakeEmbeddingModel({"CAPITULO C\nletra C": (1.0,), "¿qué letra?": (1.0,)})
    titled = fragment("Artículo 1°", "letra C", headings=("CAPITULO C",))

    await EvaluateRetrieval(model).execute([titled], [question("q1", "¿qué letra?")])

    assert model.documents == ["CAPITULO C\nletra C"]
    assert with_headings(titled) == "CAPITULO C\nletra C"


def test_cosine_ignores_the_length_of_the_vectors() -> None:
    assert cosine(Embedding("m", (1.0, 1.0)), Embedding("m", (3.0, 3.0))) == pytest.approx(1.0)
    assert cosine(Embedding("m", (1.0, 0.0)), Embedding("m", (0.0, 2.0))) == pytest.approx(0.0)
    assert cosine(Embedding("m", (0.0, 0.0)), Embedding("m", (1.0, 0.0))) == 0.0


def test_cosine_rejects_vectors_of_different_dimensions() -> None:
    with pytest.raises(ValueError, match="dimensiones"):
        cosine(Embedding("m", (1.0,)), Embedding("m", (1.0, 0.0)))
