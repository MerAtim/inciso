import json
from collections.abc import Sequence
from typing import ClassVar

import httpx2
import pytest

from inciso import embed_corpus
from inciso.config import Settings
from inciso.normativa.application.embed_corpus import PendingFragment
from inciso.normativa.domain.embedding import Embedding

pytestmark = pytest.mark.anyio


class FakeStore:
    saved: ClassVar[list[tuple[int, Embedding]]] = []

    def __init__(self, _: object) -> None:
        FakeStore.saved = []

    async def pending(self, model: str) -> list[PendingFragment]:
        return [PendingFragment(7, (), "ARTÍCULO 6°.- CAE.")]

    async def save(self, vectors: Sequence[tuple[int, Embedding]]) -> None:
        FakeStore.saved.extend(vectors)


@pytest.fixture(autouse=True)
def fake_store(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embed_corpus, "SqlAlchemyEmbeddingStore", FakeStore)


async def test_run_embeds_with_the_configured_model(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("INFO")
    requested: list[str] = []

    def ollama(request: httpx2.Request) -> httpx2.Response:
        requested.append(json.loads(request.content)["model"])
        return httpx2.Response(200, json={"embeddings": [[0.1, 0.2]]})

    code = await embed_corpus.run(settings, transport=httpx2.MockTransport(ollama))

    assert code == 0
    assert requested == [settings.embedding_model]
    assert [fragment_id for fragment_id, _ in FakeStore.saved] == [7]
    assert f"1 fragmentos recibieron vector con {settings.embedding_model}" in caplog.text


async def test_run_reports_a_failing_model(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    transport = httpx2.MockTransport(lambda _: httpx2.Response(404, json={"error": "not found"}))

    assert await embed_corpus.run(settings, transport=transport) == 1
    assert "No se completaron los vectores" in caplog.text
    assert FakeStore.saved == []


def test_main_has_no_options() -> None:
    with pytest.raises(SystemExit):
        embed_corpus.main(["--model", "otro"])
