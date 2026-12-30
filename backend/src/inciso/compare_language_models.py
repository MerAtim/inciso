"""Comando: compara modelos de lenguaje con el set de evaluación (ADR-0005).

Para cada pregunta busca una vez, con la búsqueda híbrida, y le pasa los mismos fragmentos
a cada modelo. Necesita la base con el corpus y sus vectores, y Ollama con el modelo de
vectores y los modelos a comparar. En CPU tarda: del orden de un minuto por respuesta.

Uso, desde backend/:
  uv run python -m inciso.compare_language_models --model qwen3.5:4b --model gemma4:e4b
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

from inciso.answering.infrastructure.ollama_language_model import OllamaLanguageModel
from inciso.config import Settings, get_settings
from inciso.dev_server import loop_factory_for
from inciso.evaluation.application.evaluate_generation import (
    Case,
    EvaluateGeneration,
    GenerationRun,
)
from inciso.evaluation.infrastructure.generation_report import (
    generation_details,
    generation_table,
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

logger = logging.getLogger("inciso.compare_language_models")

DEFAULT_QUESTIONS = Path("evaluation/questions.toml")
# Fragmentos en el contexto del modelo (ADR-0010).
CONTEXT_FRAGMENTS = 5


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
            search = SearchNormativa(
                embeddings, SqlAlchemyFragmentIndex(engine), glossary=load_glossary()
            )
            try:
                cases: list[Case] = [
                    (q, [hit.fragment for hit in await search.execute(q.text, CONTEXT_FRAGMENTS)])
                    for q in questions
                ]
            except EmbeddingError as exc:
                logger.error("No se completó la búsqueda: %s", exc)
                return 1
            runs: list[GenerationRun] = []
            for model in args.model:
                logger.info("Respondiendo %d preguntas con %s...", len(cases), model)
                language_model = OllamaLanguageModel(client, model)
                runs.append(await EvaluateGeneration(language_model).execute(cases))
    finally:
        await engine.dispose()
    print(generation_table(runs))  # noqa: T201  # la tabla es la salida del comando
    if args.details is not None:
        detail = {run.model: generation_details(run) for run in runs}
        text = json.dumps(detail, ensure_ascii=False, indent=2)
        args.details.write_text(text + "\n", encoding="utf-8")
        logger.info("Detalle por pregunta en %s", args.details)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compara modelos de lenguaje de Inciso.")
    parser.add_argument("--model", action="append", required=True, help="modelo de Ollama")
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("--only", action="append", default=None, help="id de una pregunta")
    parser.add_argument("--details", type=Path, default=None, help="JSON con cada pregunta")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    return asyncio.run(run(args, get_settings()), loop_factory=loop_factory_for(sys.platform))


if __name__ == "__main__":
    sys.exit(main())
