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
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from inciso.answering.api.mcp_tools import build_server
from inciso.answering.application.find_fragments import FindFragments
from inciso.config import Settings, get_settings
from inciso.dev_server import loop_factory_for
from inciso.normativa.application.search_normativa import SearchNormativa
from inciso.normativa.infrastructure.ollama_embedding_model import (
    OllamaEmbeddingModel,
    prefixes_for,
)
from inciso.normativa.infrastructure.sql_fragment_index import SqlAlchemyFragmentIndex


def build(settings: Settings, engine: AsyncEngine, client: httpx2.AsyncClient) -> MCPServer:
    name = settings.embedding_model
    embeddings = OllamaEmbeddingModel(client, name, prefixes=prefixes_for(name))
    search = SearchNormativa(embeddings, SqlAlchemyFragmentIndex(engine))
    return build_server(FindFragments(search))


async def run(settings: Settings) -> None:
    engine = create_async_engine(settings.database_url.get_secret_value(), pool_pre_ping=True)
    try:
        async with httpx2.AsyncClient(base_url=str(settings.ollama_url)) as client:
            await build(settings, engine, client).run_stdio_async()
    finally:
        await engine.dispose()


def main() -> int:
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    asyncio.run(run(get_settings()), loop_factory=loop_factory_for(sys.platform))
    return 0


if __name__ == "__main__":
    sys.exit(main())
