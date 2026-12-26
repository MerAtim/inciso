"""Contra Ollama real, con un modelo ya descargado (por defecto bge-m3)."""

import os

import httpx2
import pytest

from inciso.normativa.application.embedding_model import EmbeddingError
from inciso.normativa.infrastructure.ollama_embedding_model import OllamaEmbeddingModel

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

MODEL = os.environ.get("INCISO_TEST_EMBEDDING_MODEL", "bge-m3")


async def test_documents_and_queries_share_dimensions(ollama_url: str) -> None:
    async with httpx2.AsyncClient(base_url=ollama_url) as client:
        model = OllamaEmbeddingModel(client, MODEL)
        documents = await model.embed_documents(
            ["Los monotributistas emiten comprobantes clase C.", "El remito acompaña el envío."]
        )
        query = await model.embed_query("¿Qué letra lleva mi factura?")

    assert len(documents) == 2
    assert {e.dimensions for e in documents} == {query.dimensions}
    assert {e.model for e in [*documents, query]} == {MODEL}


async def test_a_text_longer_than_the_context_fails_instead_of_being_cut(
    ollama_url: str,
) -> None:
    async with httpx2.AsyncClient(base_url=ollama_url) as client:
        model = OllamaEmbeddingModel(client, MODEL)

        with pytest.raises(EmbeddingError, match="context length"):
            await model.embed_query("factura electrónica " * 20_000)
