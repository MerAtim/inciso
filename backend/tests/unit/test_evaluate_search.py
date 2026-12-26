from collections.abc import Sequence

import pytest

from inciso.evaluation.application.evaluate_search import EvaluateSearch
from inciso.normativa.application.search_normativa import SearchHit
from tests.evaluation_fakes import key, question
from tests.search_fakes import stored

pytestmark = pytest.mark.anyio


class FixedSearch:
    def __init__(self, hits: Sequence[SearchHit]) -> None:
        self._hits = list(hits)
        self.limits: list[int] = []

    async def execute(self, question: str, limit: int) -> list[SearchHit]:
        self.limits.append(limit)
        return self._hits[:limit]


async def test_a_split_provision_counts_once_in_its_best_place() -> None:
    hits = [
        SearchHit(stored(1, "Artículo 5°"), 0.03, 0.7),
        SearchHit(stored(2, "Artículo 5°"), 0.02, 0.6),
        SearchHit(stored(3, "Artículo 9°"), 0.01, None),
    ]
    search = FixedSearch(hits)

    (result,) = await EvaluateSearch(search, depth=2).execute(
        [question("p1", "¿Algo?", "Artículo 9°")]
    )

    assert result.ranking == (key("Artículo 5°"), key("Artículo 9°"))
    assert result.first_hit == 2
    assert result.top_score == 0.7
    assert search.limits == [6]  # tres fragmentos por puesto


async def test_the_top_score_is_zero_without_a_similarity() -> None:
    search = FixedSearch([SearchHit(stored(1, "Artículo 1°"), 0.03, None)])

    (result,) = await EvaluateSearch(search).execute([question("s1", "¿Nada?")])

    assert result.top_score == 0.0


async def test_nothing_found_gives_an_empty_ranking() -> None:
    (result,) = await EvaluateSearch(FixedSearch([])).execute([question("s1", "¿Nada?")])

    assert result.ranking == ()
    assert result.top_score == 0.0
