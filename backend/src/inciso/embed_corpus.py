"""Comando: calcula con el modelo configurado los vectores que faltan en la base (ADR-0008).

Necesita Ollama corriendo con el modelo descargado. Solo calcula los fragmentos vigentes sin
vector de ese modelo, así que repetirlo después de una reingesta recalcula solo lo que cambió.

Uso, desde backend/:
  uv run python -m inciso.embed_corpus
"""

import argparse
import asyncio
import logging
import sys
from collections.abc import Sequence

import httpx2
from sqlalchemy.ext.asyncio import create_async_engine

from inciso.config import Settings, get_settings
from inciso.dev_server import loop_factory_for
from inciso.normativa.application.embed_corpus import EmbedCorpus
from inciso.normativa.application.embedding_model import EmbeddingError
from inciso.normativa.infrastructure.ollama_embedding_model import (
    OllamaEmbeddingModel,
    prefixes_for,
)
from inciso.normativa.infrastructure.sql_embedding_store import SqlAlchemyEmbeddingStore

logger = logging.getLogger("inciso.embed_corpus")


async def run(settings: Settings, *, transport: httpx2.AsyncBaseTransport | None = None) -> int:
    engine = create_async_engine(settings.database_url.get_secret_value())
    try:
        async with httpx2.AsyncClient(
            base_url=str(settings.ollama_url), transport=transport
        ) as client:
            name = settings.embedding_model
            model = OllamaEmbeddingModel(client, name, prefixes=prefixes_for(name))
            logger.info("Calculando vectores con %s...", name)
            try:
                count = await EmbedCorpus(model, SqlAlchemyEmbeddingStore(engine)).execute()
            except EmbeddingError as exc:
                logger.error("No se completaron los vectores: %s", exc)
                return 1
    finally:
        await engine.dispose()
    logger.info("%d fragmentos recibieron vector con %s", count, name)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    # Sin opciones: el modelo sale de la configuración (INCISO_EMBEDDING_MODEL).
    argparse.ArgumentParser(description="Calcula los vectores que faltan.").parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    return asyncio.run(run(get_settings()), loop_factory=loop_factory_for(sys.platform))


if __name__ == "__main__":
    sys.exit(main())
