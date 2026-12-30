"""Comando: responde una pregunta con citas verificadas, o dice "no encontré".

Necesita la base con el corpus y sus vectores, y Ollama con el modelo de vectores y el de
lenguaje. En CPU tarda alrededor de un minuto.

Uso, desde backend/:
  uv run python -m inciso.ask "¿Cuántos días tengo para pedir el CAE?"
"""

import argparse
import asyncio
import logging
import sys
from collections.abc import Sequence

import httpx2
from sqlalchemy.ext.asyncio import create_async_engine

from inciso.answering.application.answer_question import (
    Answer,
    AnswerQuestion,
    NotFound,
    QuestionError,
)
from inciso.answering.infrastructure.ollama_language_model import OllamaLanguageModel
from inciso.config import Settings, get_settings
from inciso.dev_server import loop_factory_for
from inciso.normativa.application.embedding_model import EmbeddingError
from inciso.normativa.application.search_normativa import SearchNormativa
from inciso.normativa.infrastructure.glossary_file import load_glossary
from inciso.normativa.infrastructure.ollama_embedding_model import (
    OllamaEmbeddingModel,
    prefixes_for,
)
from inciso.normativa.infrastructure.sql_fragment_index import SqlAlchemyFragmentIndex

logger = logging.getLogger("inciso.ask")


async def run(
    question: str,
    settings: Settings,
    *,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> int:
    engine = create_async_engine(settings.database_url.get_secret_value())
    try:
        async with httpx2.AsyncClient(
            base_url=str(settings.ollama_url), transport=transport
        ) as client:
            name = settings.embedding_model
            embeddings = OllamaEmbeddingModel(client, name, prefixes=prefixes_for(name))
            answer_question = AnswerQuestion(
                SearchNormativa(
                    embeddings, SqlAlchemyFragmentIndex(engine), glossary=load_glossary()
                ),
                OllamaLanguageModel(client, settings.language_model),
            )
            try:
                result = await answer_question.execute(question)
            except (QuestionError, EmbeddingError) as exc:
                logger.error("%s", exc)
                return 1
    finally:
        await engine.dispose()
    print(render(result))  # noqa: T201  # la respuesta es la salida del comando
    return 0


def render(result: Answer | NotFound) -> str:
    if isinstance(result, NotFound):
        lines = [f"No encontré una respuesta en la normativa cargada ({result.reason.value})."]
    else:
        lines = [result.text, "", "Fuentes:"]
        for source in result.sources:
            where = source.norm if source.annex is None else f"{source.norm}, {source.annex}"
            lines.append(f'* {where}, {source.provision}: "{source.quote}"')
            lines.append(f"  {source.url}")
    return "\n".join([*lines, "", result.notice])


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Responde una pregunta sobre la normativa.")
    parser.add_argument("question", help="la pregunta, entre comillas")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    return asyncio.run(
        run(args.question, get_settings()), loop_factory=loop_factory_for(sys.platform)
    )


if __name__ == "__main__":
    sys.exit(main())
