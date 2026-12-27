import asyncio
import json

import httpx2
import pytest

from inciso.answering.application.language_model import LanguageModel, LanguageModelError
from inciso.answering.infrastructure.ollama_language_model import (
    CHAT_PATH,
    OllamaLanguageModel,
)
from tests.unit.test_ollama_embedding_model import Handler

pytestmark = pytest.mark.anyio

MODEL = "qwen3.5:4b"
SCHEMA = {"type": "object"}


def _model(handler: Handler, *, timeout_seconds: float = 2.0) -> OllamaLanguageModel:
    client = httpx2.AsyncClient(
        base_url="http://ollama.test", transport=httpx2.MockTransport(handler)
    )
    return OllamaLanguageModel(
        client, MODEL, max_output_tokens=100, context_tokens=4096, timeout_seconds=timeout_seconds
    )


def test_it_implements_the_port() -> None:
    model: LanguageModel = _model(lambda _: httpx2.Response(200))
    assert model.name == MODEL


async def test_sends_the_instructions_the_context_and_the_limits() -> None:
    payloads: list[dict[str, object]] = []

    def ollama(request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == CHAT_PATH
        payloads.append(json.loads(request.content))
        return httpx2.Response(200, json={"message": {"role": "assistant", "content": "{}"}})

    text = await _model(ollama).complete("reglas", "contexto", schema=SCHEMA)

    assert text == "{}"
    (payload,) = payloads
    assert payload["messages"] == [
        {"role": "system", "content": "reglas"},
        {"role": "user", "content": "contexto"},
    ]
    assert payload["format"] == SCHEMA
    assert payload["stream"] is False
    assert payload["think"] is False
    assert payload["options"] == {"temperature": 0, "num_predict": 100, "num_ctx": 4096}


async def test_reports_a_rejected_request_with_its_reason() -> None:
    model = _model(lambda _: httpx2.Response(404, json={"error": "model not found"}))

    with pytest.raises(LanguageModelError, match="model not found"):
        await model.complete("s", "u", schema=SCHEMA)


async def test_reports_a_connection_failure_with_its_cause() -> None:
    def refuse(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("refused", request=request)

    with pytest.raises(LanguageModelError, match="ConnectError"):
        await _model(refuse).complete("s", "u", schema=SCHEMA)


async def test_gives_up_after_the_time_limit() -> None:
    async def slow(_: httpx2.Request) -> httpx2.Response:
        await asyncio.sleep(1)
        return httpx2.Response(200)

    with pytest.raises(LanguageModelError, match="TimeoutError"):
        await _model(slow, timeout_seconds=0.01).complete("s", "u", schema=SCHEMA)


@pytest.mark.parametrize(
    "body",
    [b"no es json", b"[]", b'{"message": "texto"}', b'{"message": {"content": 3}}'],
)
async def test_rejects_a_response_without_text(body: bytes) -> None:
    model = _model(lambda _: httpx2.Response(200, content=body))

    with pytest.raises(LanguageModelError, match="no trae el texto"):
        await model.complete("s", "u", schema=SCHEMA)
