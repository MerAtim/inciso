"""Comando: servidor MCP con la búsqueda de normativa, por stdio (ADR-0014).

Lo lanza el cliente MCP, no una persona. Necesita la base con el corpus y sus vectores, y
Ollama con el modelo de vectores. La salida estándar es del protocolo: los registros van a la
salida de errores.

Uso, desde backend/:
  uv run python -m inciso.mcp_server
"""

import asyncio
import logging
import sys

import httpx2
from mcp.server.mcpserver import MCPServer
from opentelemetry.trace import Tracer
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from inciso.answering.api.mcp_tools import Finder, build_server
from inciso.answering.application.answer_question import Search
from inciso.answering.application.find_fragments import FindFragments
from inciso.config import Settings, get_settings
from inciso.dev_server import loop_factory_for
from inciso.normativa.application.embedding_model import EmbeddingModel
from inciso.normativa.application.search_normativa import FragmentIndex, SearchNormativa
from inciso.normativa.infrastructure.glossary_file import load_glossary
from inciso.normativa.infrastructure.ollama_embedding_model import (
    OllamaEmbeddingModel,
    prefixes_for,
)
from inciso.normativa.infrastructure.sql_fragment_index import SqlAlchemyFragmentIndex
from inciso.tracing import (
    TRACER_NAME,
    TracedEmbeddingModel,
    TracedFinder,
    TracedFragmentIndex,
    TracedSearch,
    tracer_provider,
)


def build(
    settings: Settings,
    engine: AsyncEngine,
    client: httpx2.AsyncClient,
    tracer: Tracer | None = None,
) -> MCPServer:
    name = settings.embedding_model
    embeddings: EmbeddingModel = OllamaEmbeddingModel(client, name, prefixes=prefixes_for(name))
    index: FragmentIndex = SqlAlchemyFragmentIndex(engine)
    if tracer is not None:
        embeddings = TracedEmbeddingModel(embeddings, tracer)
        index = TracedFragmentIndex(index, tracer)
    search: Search = SearchNormativa(embeddings, index, glossary=load_glossary())
    if tracer is not None:
        search = TracedSearch(search, tracer)
    finder: Finder = FindFragments(search)
    if tracer is not None:
        finder = TracedFinder(finder, tracer)
    return build_server(finder)


async def run(settings: Settings) -> None:
    # Las trazas a la consola van a la salida de errores: la estándar es del protocolo.
    traces = tracer_provider(settings)
    tracer = traces.get_tracer(TRACER_NAME) if traces is not None else None
    engine = create_async_engine(settings.database_url.get_secret_value(), pool_pre_ping=True)
    try:
        async with httpx2.AsyncClient(base_url=str(settings.ollama_url)) as client:
            await build(settings, engine, client, tracer).run_stdio_async()
    finally:
        await engine.dispose()
        if traces is not None:
            traces.shutdown()


def main() -> int:
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    asyncio.run(run(get_settings()), loop_factory=loop_factory_for(sys.platform))
    return 0


if __name__ == "__main__":
    sys.exit(main())
