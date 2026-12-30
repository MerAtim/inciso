"""Comando: mide la búsqueda híbrida con el fixture y falla si queda debajo del mínimo, o si
el umbral de "no encontré" deja pasar una pregunta que no tiene respuesta (ADR-0017).

Es el chequeo de la CI (ADR-0005): carga en la base el corpus del fixture con sus vectores
y usa los vectores guardados de las preguntas, así que no necesita Ollama ni la normativa
descargada. Sobre una base con el mismo corpus ingerido, solo suma lo que falte.

Uso, desde backend/:
  uv run python -m inciso.check_retrieval
"""

import argparse
import asyncio
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy.ext.asyncio import create_async_engine

from inciso.answering.application.answer_question import (
    DEFAULT_THRESHOLD,
    MAX_FRAGMENTS,
    Search,
    max_similarity,
)
from inciso.config import Settings, get_settings
from inciso.dev_server import loop_factory_for
from inciso.evaluation.application.evaluate_search import EvaluateSearch
from inciso.evaluation.domain.metrics import Minimum, shortfalls
from inciso.evaluation.domain.question import Question
from inciso.evaluation.infrastructure.corpus_fixture import (
    FixtureEmbeddingModel,
    FixtureError,
    from_json,
    load_corpus,
)
from inciso.evaluation.infrastructure.question_file import load_questions
from inciso.evaluation.infrastructure.retrieval_report import metrics_table
from inciso.normativa.application.embedding_model import EmbeddingError
from inciso.normativa.application.search_normativa import SearchMode, SearchNormativa
from inciso.normativa.infrastructure.glossary_file import load_glossary
from inciso.normativa.infrastructure.sql_fragment_index import SqlAlchemyFragmentIndex

logger = logging.getLogger("inciso.check_retrieval")

DEFAULT_QUESTIONS = Path("evaluation/questions.toml")
DEFAULT_FIXTURE = Path("evaluation/fixture.json")
K = 5
# Medido en el ADR-0009: 86% y 0,75. El margen es de unas dos preguntas, para que un cambio
# que empeora una sola no corte, pero uno que rompe la búsqueda sí.
MINIMUM = Minimum(hit_at_k=0.80, mrr=0.70)


async def run(args: argparse.Namespace, settings: Settings) -> int:
    questions = load_questions(args.questions)
    try:
        fixture = from_json(args.fixture.read_text(encoding="utf-8"))
    except (OSError, FixtureError) as exc:
        logger.error("No se pudo leer el fixture: %s", exc)
        return 1
    engine = create_async_engine(settings.database_url.get_secret_value())
    try:
        await load_corpus(engine, fixture)
        search = SearchNormativa(
            FixtureEmbeddingModel(fixture),
            SqlAlchemyFragmentIndex(engine),
            mode=SearchMode.HYBRID,
            glossary=load_glossary(),
        )
        results = await EvaluateSearch(search).execute(questions)
        passing = await threshold_problems(search, questions, DEFAULT_THRESHOLD)
    except (FixtureError, EmbeddingError) as exc:
        logger.error("No se completó la medición: %s", exc)
        return 1
    finally:
        await engine.dispose()
    print(metrics_table([(SearchMode.HYBRID, results)], k=K, label="Búsqueda"))  # noqa: T201
    problems = shortfalls(results, MINIMUM, k=K) + passing
    for problem in problems:
        logger.error("%s", problem)
    return 1 if problems else 0


async def threshold_problems(
    search: Search, questions: Sequence[Question], threshold: float
) -> list[str]:
    """Las preguntas sin respuesta en el corpus (sin disposiciones esperadas) que pasarían el
    umbral: con ellas, el modelo redactaría con normas que no responden. Las que tienen
    respuesta y quedan debajo se informan, pero no fallan: "no encontré" de más es el error
    preferible (ADR-0005)."""
    problems: list[str] = []
    below: list[str] = []
    for question in questions:
        similarity = max_similarity(await search.execute(question.text, MAX_FRAGMENTS))
        if not question.expected and similarity >= threshold:
            problems.append(
                f"{question.id} no tiene respuesta y pasa el umbral de no encontré: "
                f"parecido {similarity:.3f}, umbral {threshold}"
            )
        elif question.expected and similarity < threshold:
            below.append(f"{question.id} ({similarity:.3f})")
    if below:
        logger.info("Con respuesta, debajo del umbral de %s: %s", threshold, ", ".join(below))
    return problems


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mide la búsqueda con el fixture.")
    parser.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE)
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    return asyncio.run(run(args, get_settings()), loop_factory=loop_factory_for(sys.platform))


if __name__ == "__main__":
    sys.exit(main())
