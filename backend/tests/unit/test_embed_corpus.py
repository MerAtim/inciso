from collections.abc import Sequence

import pytest

from inciso.normativa.application.embed_corpus import EmbedCorpus, PendingFragment
from inciso.normativa.domain.embedding import Embedding
from tests.evaluation_fakes import FakeEmbeddingModel

pytestmark = pytest.mark.anyio

PENDING = [
    PendingFragment(1, ("CAPITULO C",), "letra C"),
    PendingFragment(2, (), "remitos"),
    PendingFragment(3, (), "tamaño"),
]
VECTORS = {"CAPITULO C\nletra C": (1.0, 0.0), "remitos": (0.0, 1.0), "tamaño": (0.5, 0.5)}


class FakeStore:
    def __init__(self, pending: list[PendingFragment]) -> None:
        self._pending = pending
        self.asked: list[str] = []
        self.saved: list[list[tuple[int, Embedding]]] = []

    async def pending(self, model: str) -> list[PendingFragment]:
        self.asked.append(model)
        return self._pending

    async def save(self, vectors: Sequence[tuple[int, Embedding]]) -> None:
        self.saved.append(list(vectors))


async def test_embeds_pending_fragments_with_their_headings_and_saves_each_chunk() -> None:
    model = FakeEmbeddingModel(VECTORS, name="qwen3-embedding:0.6b")
    store = FakeStore(PENDING)

    count = await EmbedCorpus(model, store, chunk_size=2).execute()

    assert count == 3
    assert store.asked == ["qwen3-embedding:0.6b"]
    assert model.documents == ["CAPITULO C\nletra C", "remitos", "tamaño"]
    assert [[fragment_id for fragment_id, _ in chunk] for chunk in store.saved] == [[1, 2], [3]]
    assert store.saved[0][0][1] == Embedding("qwen3-embedding:0.6b", (1.0, 0.0))


async def test_nothing_pending_means_nothing_to_do() -> None:
    model = FakeEmbeddingModel({})
    store = FakeStore([])

    assert await EmbedCorpus(model, store).execute() == 0
    assert store.saved == []


def test_rejects_an_empty_chunk() -> None:
    with pytest.raises(ValueError, match="tanda"):
        EmbedCorpus(FakeEmbeddingModel({}), FakeStore([]), chunk_size=0)
