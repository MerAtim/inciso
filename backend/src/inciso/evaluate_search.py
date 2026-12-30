"""Comando: mide la búsqueda contra la base con el set de evaluación (ADR-0005).

Necesita la base con el corpus ingerido y sus vectores (inciso.embed_corpus), y Ollama con
el modelo configurado para vectorizar las preguntas. Sin --mode mide los tres modos.

Uso, desde backend/:
  uv run python -m inciso.evaluate_search
  uv run python -m inciso.evaluate_search --mode hibrida --details ../data/busqueda.json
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

from inciso.config import Settings, get_settings
from inciso.dev_server import loop_factory_for
from inciso.evaluation.application.evaluate_search import EvaluateSearch
from inciso.evaluation.domain.metrics import QuestionResult
from inciso.evaluation.infrastructure.question_file import load_questions
from inciso.evaluation.infrastructure.retrieval_report import metrics_table, question_details
from inciso.normativa.application.embedding_model import EmbeddingError
from inciso.normativa.application.search_normativa import SearchMode, SearchNormativa
from inciso.normativa.infrastructure.glossary_file import load_glossary
from inciso.normativa.infrastructure.ollama_embedding_model import (
    OllamaEmbeddingModel,
    prefixes_for,
)
from inciso.normativa.infrastructure.sql_fragment_index import SqlAlchemyFragmentIndex

logger = logging.getLogger("inciso.evaluate_search")

DEFAULT_QUESTIONS = Path("evaluation/questions.toml")
DEFAULT_K = 5


async def run(
    args: argparse.Namespace,
    settings: Settings,
    *,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> int:
    questions = load_questions(args.questions)
    modes = [SearchMode(mode) for mode in args.mode] if args.mode else list(SearchMode)
    engine = create_async_engine(settings.database_url.get_secret_value())
    runs: list[tuple[str, tuple[QuestionResult, ...]]] = []
    try:
        async with httpx2.AsyncClient(
            base_url=str(settings.ollama_url), transport=transport
        ) as client:
            name = settings.embedding_model
            model = OllamaEmbeddingModel(client, name, prefixes=prefixes_for(name))
            index = SqlAlchemyFragmentIndex(engine)
            for mode in modes:
                logger.info("Buscando en modo %s...", mode)
                search = SearchNormativa(model, index, mode=mode, glossary=load_glossary())
                try:
                    runs.append((mode, await EvaluateSearch(search).execute(questions)))
                except EmbeddingError as exc:
                    logger.error("No se completó la medición: %s", exc)
                    return 1
    finally:
        await engine.dispose()
    print(metrics_table(runs, k=args.k, label="Búsqueda"))  # noqa: T201  # la salida del comando
    if args.details is not None:
        detail = {mode: question_details(results, k=args.k) for mode, results in runs}
        text = json.dumps(detail, ensure_ascii=False, indent=2)
        args.details.write_text(text + "\n", encoding="utf-8")
        logger.info("Detalle por pregunta en %s", args.details)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mide la búsqueda de Inciso contra la base.")
    parser.add_argument(
        "--mode", action="append", choices=[mode.value for mode in SearchMode], default=None
    )
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("-k", type=int, default=DEFAULT_K, help="puestos que cuentan como acierto")
    parser.add_argument("--details", type=Path, default=None, help="JSON con cada pregunta")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    return asyncio.run(run(args, get_settings()), loop_factory=loop_factory_for(sys.platform))


if __name__ == "__main__":
    sys.exit(main())
