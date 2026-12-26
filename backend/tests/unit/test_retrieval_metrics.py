import pytest

from inciso.evaluation.domain.metrics import QuestionResult, summarize
from inciso.evaluation.domain.question import QuestionKind
from tests.evaluation_fakes import key, question


def _result(
    expected: tuple[str, ...], ranking: tuple[str, ...], score: float = 0.5
) -> QuestionResult:
    return QuestionResult(
        question("q", "¿?", *expected), tuple(key(p) for p in ranking), top_score=score
    )


def test_first_hit_is_the_rank_of_any_expected_provision() -> None:
    result = _result(("Artículo 3°", "Artículo 9°"), ("Artículo 1°", "Artículo 9°", "Artículo 3°"))

    assert result.first_hit == 2
    assert not result.hit_at(1)
    assert result.hit_at(2)


def test_no_hit_when_the_answer_is_not_in_the_ranking() -> None:
    result = _result(("Artículo 3°",), ("Artículo 1°",))

    assert result.first_hit is None
    assert not result.hit_at(5)


def test_summarizes_each_kind() -> None:
    results = [
        _result(("Artículo 1°",), ("Artículo 1°", "Artículo 2°"), score=0.8),
        _result(("Artículo 2°",), ("Artículo 1°", "Artículo 2°"), score=0.6),
        _result(("Artículo 3°",), ("Artículo 1°", "Artículo 2°"), score=0.7),
        _result((), ("Artículo 1°",), score=0.3),
    ]

    direct, unanswerable = summarize(results, k=2)

    assert direct.kind is QuestionKind.DIRECT
    assert direct.questions == 3
    assert direct.hit_at_1 == pytest.approx(1 / 3)
    assert direct.hit_at_k == pytest.approx(2 / 3)
    assert direct.mrr == pytest.approx((1 + 1 / 2 + 0) / 3)
    assert direct.top_score == pytest.approx(0.7)
    assert unanswerable.kind is QuestionKind.UNANSWERABLE
    assert (unanswerable.hit_at_1, unanswerable.hit_at_k, unanswerable.mrr) == (None, None, None)
    assert unanswerable.top_score == pytest.approx(0.3)
