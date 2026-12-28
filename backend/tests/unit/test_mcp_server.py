from collections.abc import Sequence

import httpx2
import pytest
from mcp import Client
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from sqlalchemy.ext.asyncio import create_async_engine

from inciso import mcp_server
from inciso.answering.api.mcp_tools import TOOL_NAME
from inciso.config import Settings
from inciso.normativa.application.search_normativa import StoredFragment
from inciso.normativa.domain.embedding import Embedding
from inciso.tracing import TRACER_NAME
from tests.search_fakes import URL, stored

pytestmark = pytest.mark.anyio


class FakeIndex:
    def __init__(self, _: object) -> None:
        pass

    async def semantic(self, query: Embedding, limit: int) -> list[tuple[int, float]]:
        return [(1, 0.8)]

    async def lexical(self, text: str, limit: int) -> list[int]:
        return []

    async def fetch(self, ids: Sequence[int]) -> list[StoredFragment]:
        return [stored(1, "Artículo 9°")]


def ollama(request: httpx2.Request) -> httpx2.Response:
    assert request.url.path == "/api/embed"
    return httpx2.Response(200, json={"embeddings": [[0.1, 0.2]]})


async def test_builds_the_server_with_the_real_search(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mcp_server, "SqlAlchemyFragmentIndex", FakeIndex)
    engine = create_async_engine(settings.database_url.get_secret_value())
    transport = httpx2.MockTransport(ollama)

    async with (
        httpx2.AsyncClient(base_url="http://ollama", transport=transport) as http,
        Client(mcp_server.build(settings, engine, http)) as client,
    ):
        result = await client.call_tool(TOOL_NAME, {"pregunta": "¿Cuántos días?"})

    await engine.dispose()
    assert result.structured_content["fragmentos"][0]["enlace"] == URL


async def test_traces_the_search_when_asked(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mcp_server, "SqlAlchemyFragmentIndex", FakeIndex)
    engine = create_async_engine(settings.database_url.get_secret_value())
    transport = httpx2.MockTransport(ollama)
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer(TRACER_NAME)

    async with (
        httpx2.AsyncClient(base_url="http://ollama", transport=transport) as http,
        Client(mcp_server.build(settings, engine, http, tracer)) as client,
    ):
        await client.call_tool(TOOL_NAME, {"pregunta": "¿Cuántos días?"})

    await engine.dispose()
    names = {span.name for span in exporter.get_finished_spans()}
    assert {"inciso.consulta", "inciso.busqueda", "inciso.vector_de_la_pregunta"} <= names
