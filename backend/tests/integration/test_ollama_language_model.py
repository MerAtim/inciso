"""Contra Ollama real, con un modelo de lenguaje ya descargado (por defecto gemma4:e4b)."""

import os

import httpx2
import pytest

from inciso.answering.application.prompt import SYSTEM, render_context
from inciso.answering.domain.model_answer import ANSWER_SCHEMA, parse_model_answer
from inciso.answering.infrastructure.ollama_language_model import OllamaLanguageModel
from tests.search_fakes import stored

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

MODEL = os.environ.get("INCISO_TEST_LANGUAGE_MODEL", "gemma4:e4b")


async def test_answers_with_the_requested_format(ollama_url: str) -> None:
    fragment = stored(1, "Artículo 9°")
    async with httpx2.AsyncClient(base_url=ollama_url) as client:
        model = OllamaLanguageModel(client, MODEL)
        raw = await model.complete(
            SYSTEM, render_context("¿Qué dice el artículo 9°?", [fragment]), schema=ANSWER_SCHEMA
        )

    parse_model_answer(raw)  # falla si no cumple el formato
