import asyncio
import json
from collections.abc import Callable, Coroutine

import httpx2
import pytest

from inciso.normativa.application.embedding_model import EmbeddingError, EmbeddingModel
from inciso.normativa.infrastructure.ollama_embedding_model import (
    EMBED_PATH,
    KNOWN_PREFIXES,
    OllamaEmbeddingModel,
    Prefixes,
    prefixes_for,
)

pytestmark = pytest.mark.anyio

MODEL = "bge-m3"
NO_PREFIXES = Prefixes()

type Handler = (
    Callable[[httpx2.Request], httpx2.Response]
    | Callable[[httpx2.Request], Coroutine[None, None, httpx2.Response]]
)


def _model(
    handler: Handler,
    *,
    prefixes: Prefixes = NO_PREFIXES,
    batch_size: int = 16,
    timeout_seconds: float = 2.0,
) -> OllamaEmbeddingModel:
    client = httpx2.AsyncClient(
        base_url="http://ollama.test", transport=httpx2.MockTransport(handler)
    )
    return OllamaEmbeddingModel(
        client,
        MODEL,
        prefixes=prefixes,
        batch_size=batch_size,
        timeout_seconds=timeout_seconds,
    )


class FakeOllama:
    """Devuelve un vector por texto: [largo del texto, posición en el lote]."""

    def __init__(self) -> None:
        self.payloads: list[dict[str, object]] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == EMBED_PATH
        payload = json.loads(request.content)
        self.payloads.append(payload)
        vectors = [[len(text), index] for index, text in enumerate(payload["input"])]
        return httpx2.Response(200, json={"model": payload["model"], "embeddings": vectors})


def test_is_an_embedding_model() -> None:
    model: EmbeddingModel = _model(FakeOllama())

    assert model.name == MODEL


async def test_embeds_documents_in_order_with_the_document_prefix() -> None:
    ollama = FakeOllama()

    embeddings = await _model(ollama, prefixes=Prefixes(document="doc: ")).embed_documents(
        ["a", "bbb"]
    )

    assert [e.values for e in embeddings] == [(6.0, 0.0), (8.0, 1.0)]
    assert {e.model for e in embeddings} == {MODEL}
    assert ollama.payloads == [{"model": MODEL, "input": ["doc: a", "doc: bbb"], "truncate": False}]


async def test_splits_documents_into_batches() -> None:
    ollama = FakeOllama()

    embeddings = await _model(ollama, batch_size=2).embed_documents(["a", "b", "c", "d", "e"])

    assert [p["input"] for p in ollama.payloads] == [["a", "b"], ["c", "d"], ["e"]]
    assert [e.values[1] for e in embeddings] == [0.0, 1.0, 0.0, 1.0, 0.0]


async def test_no_documents_means_no_request() -> None:
    ollama = FakeOllama()

    assert await _model(ollama).embed_documents([]) == []
    assert ollama.payloads == []


async def test_embeds_a_query_with_the_query_prefix() -> None:
    ollama = FakeOllama()

    embedding = await _model(ollama, prefixes=Prefixes(query="query: ")).embed_query("¿letra C?")

    assert embedding.values == (16.0, 0.0)
    assert ollama.payloads[0]["input"] == ["query: ¿letra C?"]


def test_rejects_an_empty_batch_size() -> None:
    with pytest.raises(ValueError, match="lote"):
        _model(FakeOllama(), batch_size=0)


async def test_reports_the_reason_ollama_gives() -> None:
    def handler(_: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(404, json={"error": f'model "{MODEL}" not found, try pulling it'})

    with pytest.raises(EmbeddingError, match="not found, try pulling it"):
        await _model(handler).embed_query("hola")


async def test_reports_the_status_when_the_error_has_no_reason() -> None:
    with pytest.raises(EmbeddingError, match="HTTP 500"):
        await _model(lambda _: httpx2.Response(500, text="falla")).embed_query("hola")


async def test_reports_a_failed_connection() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("conexión rechazada", request=request)

    with pytest.raises(EmbeddingError, match=r"no respondió .*\(ConnectError\)"):
        await _model(handler).embed_query("hola")


async def test_each_request_uses_its_own_timeout_and_not_the_client_one() -> None:
    timeouts: list[object] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        timeouts.append(request.extensions["timeout"])
        return httpx2.Response(200, json={"embeddings": [[0.1]]})

    await _model(handler, timeout_seconds=120.0).embed_query("hola")

    assert timeouts == [dict.fromkeys(("connect", "read", "write", "pool"), 120.0)]


async def test_reports_a_slow_answer() -> None:
    async def slow(_: httpx2.Request) -> httpx2.Response:
        await asyncio.sleep(1)
        return httpx2.Response(200, json={"embeddings": [[0.1]]})

    with pytest.raises(EmbeddingError, match="no respondió"):
        await _model(slow, timeout_seconds=0.05).embed_query("hola")


@pytest.mark.parametrize(
    "response",
    [
        httpx2.Response(200, text="no es JSON"),
        httpx2.Response(200, json=[[0.1]]),
        httpx2.Response(200, json={"embeddings": [[0.1], [0.2]]}),
        httpx2.Response(200, json={"embeddings": []}),
    ],
    ids=["no-json", "lista", "de-mas", "de-menos"],
)
async def test_rejects_an_answer_without_one_vector_per_text(response: httpx2.Response) -> None:
    with pytest.raises(EmbeddingError, match="un vector por texto"):
        await _model(lambda _: response).embed_query("hola")


@pytest.mark.parametrize(
    "body",
    [
        '{"embeddings": [["0.1"]]}',
        '{"embeddings": [[true]]}',
        '{"embeddings": [0.1]}',
        '{"embeddings": [[]]}',
        '{"embeddings": [[NaN]]}',
    ],
    ids=["texto", "booleano", "no-lista", "vacio", "nan"],
)
async def test_rejects_invalid_vectors(body: str) -> None:
    with pytest.raises(EmbeddingError, match="vector inválido"):
        await _model(lambda _: httpx2.Response(200, text=body)).embed_query("hola")


async def test_rejects_vectors_of_different_dimensions_across_batches() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        size = len(json.loads(request.content)["input"])
        return httpx2.Response(200, json={"embeddings": [[0.1] * (size + 1)] * size})

    with pytest.raises(EmbeddingError, match="dimensiones distintas"):
        await _model(handler, batch_size=2).embed_documents(["a", "b", "c"])


def test_knows_the_prefixes_of_a_model_with_or_without_its_tag() -> None:
    assert prefixes_for("embeddinggemma") == KNOWN_PREFIXES["embeddinggemma"]
    assert prefixes_for("qwen3-embedding:0.6b").query.startswith("Instruct: ")
    assert prefixes_for("bge-m3:latest") == Prefixes()


def test_an_unknown_model_needs_its_prefixes_first() -> None:
    with pytest.raises(ValueError, match="KNOWN_PREFIXES"):
        prefixes_for("modelo-nuevo")
