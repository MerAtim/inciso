import asyncio
from collections.abc import Callable

import httpx2
import pytest

from inciso.health.infrastructure.ollama_probe import VERSION_PATH, OllamaProbe

pytestmark = pytest.mark.anyio

type Handler = Callable[[httpx2.Request], httpx2.Response]


def _probe(handler: Handler, *, timeout_seconds: float = 2.0) -> OllamaProbe:
    client = httpx2.AsyncClient(
        base_url="http://ollama.test", transport=httpx2.MockTransport(handler)
    )
    return OllamaProbe(client, timeout_seconds=timeout_seconds)


async def test_reachable_when_ollama_answers_its_version() -> None:
    requested: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requested.append(request.url.path)
        return httpx2.Response(200, json={"version": "0.30.0"})

    assert await _probe(handler).is_reachable()
    assert requested == [VERSION_PATH]


@pytest.mark.parametrize(
    "response",
    [
        httpx2.Response(500, json={"version": "0.30.0"}),
        httpx2.Response(200, text="no es JSON"),
        httpx2.Response(200, json=["0.30.0"]),
        httpx2.Response(200, json={"version": 30}),
        httpx2.Response(200, json={}),
    ],
    ids=["error-http", "no-json", "lista", "version-no-texto", "sin-version"],
)
async def test_unreachable_when_answer_is_not_ollama(response: httpx2.Response) -> None:
    assert not await _probe(lambda _: response).is_reachable()


async def test_unreachable_when_connection_fails() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("conexión rechazada", request=request)

    assert not await _probe(handler).is_reachable()


async def test_unreachable_when_ollama_takes_too_long() -> None:
    async def slow(_: httpx2.Request) -> httpx2.Response:
        await asyncio.sleep(1)
        return httpx2.Response(200, json={"version": "0.30.0"})

    client = httpx2.AsyncClient(base_url="http://ollama.test", transport=httpx2.MockTransport(slow))

    assert not await OllamaProbe(client, timeout_seconds=0.05).is_reachable()
