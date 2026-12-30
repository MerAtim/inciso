"""Comando: evalúa de punta a punta las respuestas al set de evaluación (ADR-0005).

Corre cada pregunta por el caso de uso completo, con el modelo de lenguaje real: búsqueda,
umbral, modelo y verificación de citas. Necesita la base con el corpus y sus vectores, y
Ollama con los dos modelos. En CPU tarda: alrededor de un minuto por pregunta respondida.

Uso, desde backend/:
  uv run python -m inciso.evaluate_answers --details ../data/respuestas.json
"""

import argparse
import asyncio
import json
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

import httpx2
from sqlalchemy.ext.asyncio import create_async_engine

from inciso.answering.application.answer_question import AnswerQuestion
from inciso.answering.infrastructure.ollama_language_model import OllamaLanguageModel
from inciso.config import Settings, get_settings
from inciso.dev_server import loop_factory_for
from inciso.evaluation.application.evaluate_answers import EvaluateAnswers
from inciso.evaluation.infrastructure.answer_report import (
    answer_details,
    answers_table,
    reasons_table,
)
from inciso.evaluation.infrastructure.question_file import load_questions
from inciso.normativa.application.embedding_model import EmbeddingError
from inciso.normativa.application.search_normativa import SearchNormativa
from inciso.normativa.infrastructure.glossary_file import load_glossary
from inciso.normativa.infrastructure.ollama_embedding_model import (
    OllamaEmbeddingModel,
    prefixes_for,
)
from inciso.normativa.infrastructure.sql_fragment_index import SqlAlchemyFragmentIndex

logger = logging.getLogger("inciso.evaluate_answers")

DEFAULT_QUESTIONS = Path("evaluation/questions.toml")


async def run(
    args: argparse.Namespace,
    settings: Settings,
    *,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> int:
    questions = load_questions(args.questions)
    if args.only:
        questions = [q for q in questions if q.id in set(args.only)]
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
            logger.info(
                "Respondiendo %d preguntas con %s...", len(questions), settings.language_model
            )
            try:
                results = await EvaluateAnswers(answer_question).execute(questions)
            except EmbeddingError as exc:
                logger.error("No se completó la evaluación: %s", exc)
                return 1
    finally:
        await engine.dispose()
    print(answers_table(results))  # noqa: T201  # las tablas son la salida del comando
    print()  # noqa: T201
    print(reasons_table(results))  # noqa: T201
    if args.details is not None:
        text = json.dumps(answer_details(results), ensure_ascii=False, indent=2)
        args.details.write_text(text + "\n", encoding="utf-8")
        logger.info("Detalle por pregunta en %s", args.details)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evalúa de punta a punta las respuestas.")
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("--only", action="append", default=None, help="id de una pregunta")
    parser.add_argument("--details", type=Path, default=None, help="JSON con cada pregunta")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    return asyncio.run(run(args, get_settings()), loop_factory=loop_factory_for(sys.platform))


if __name__ == "__main__":
    sys.exit(main())
