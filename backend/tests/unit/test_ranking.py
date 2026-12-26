import pytest

from inciso.normativa.domain.ranking import reciprocal_rank_fusion


def test_an_item_high_in_both_rankings_comes_first() -> None:
    fused = reciprocal_rank_fusion([["a", "b", "c"], ["b", "c", "a"]], k=1)

    assert [item for item, _ in fused] == ["b", "a", "c"]
    assert fused[0][1] == pytest.approx(1 / 3 + 1 / 2)


def test_an_item_in_one_ranking_still_counts() -> None:
    fused = dict(reciprocal_rank_fusion([["a"], ["b", "c"]], k=60))

    assert fused == {"a": 1 / 61, "b": 1 / 61, "c": 1 / 62}


def test_ties_keep_the_order_they_appeared_in() -> None:
    assert [item for item, _ in reciprocal_rank_fusion([["a"], ["b"]])] == ["a", "b"]


def test_a_single_ranking_keeps_its_order() -> None:
    assert [item for item, _ in reciprocal_rank_fusion([[3, 1, 2]])] == [3, 1, 2]


def test_no_rankings_give_nothing() -> None:
    assert reciprocal_rank_fusion([]) == []


def test_k_must_be_positive() -> None:
    with pytest.raises(ValueError, match="al menos 1"):
        reciprocal_rank_fusion([["a"]], k=0)
