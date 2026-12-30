"""Comando: genera el fixture de la evaluación desde la base (ADR-0005).

Necesita la base con el corpus y sus vectores (inciso.embed_corpus) y Ollama con el modelo
configurado, para vectorizar las preguntas del set. Hay que regenerarlo cuando cambian el
corpus, el modelo o las preguntas.

Uso, desde backend/:
  uv run python -m inciso.export_fixture
"""

import argparse
import asyncio
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

import httpx2
from sqlalchemy.ext.asyncio import create_async_engine

from inciso.config import Settings, get_settings
from inciso.dev_server import loop_factory_for
from inciso.evaluation.infrastructure.corpus_fixture import (
    CorpusFixture,
    export_corpus,
    to_json,
)
from inciso.evaluation.infrastructure.question_file import load_questions
from inciso.normativa.application.embedding_model import EmbeddingError
from inciso.normativa.domain.query import search_text
from inciso.normativa.infrastructure.ollama_embedding_model import (
    OllamaEmbeddingModel,
    prefixes_for,
)

logger = logging.getLogger("inciso.export_fixture")

DEFAULT_QUESTIONS = Path("evaluation/questions.toml")
DEFAULT_FIXTURE = Path("evaluation/fixture.json")


async def run(
    args: argparse.Namespace,
    settings: Settings,
    *,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> int:
    questions = load_questions(args.questions)
    name = settings.embedding_model
    engine = create_async_engine(settings.database_url.get_secret_value())
    try:
        corpus = await export_corpus(engine, name)
    finally:
        await engine.dispose()
    if not corpus:
        logger.error("La base no tiene normas: corré inciso.ingest_corpus")
        return 1
    missing = sum(
        fragment.in_force and vector is None
        for norm in corpus
        for fragment, vector in zip(norm.fragments, norm.vectors, strict=True)
    )
    if missing:
        logger.error(
            "%d fragmentos vigentes sin vector de %s: corré inciso.embed_corpus", missing, name
        )
        return 1
    async with httpx2.AsyncClient(base_url=str(settings.ollama_url), transport=transport) as client:
        model = OllamaEmbeddingModel(client, name, prefixes=prefixes_for(name))
        try:
            # La búsqueda pide el vector de la pregunta limpia (ADR-0019): ese es el que se guarda.
            # Dos preguntas pueden quedar iguales al limpiarlas: el texto lleva el id de la primera.
            texts: dict[str, str] = {}
            for question in questions:
                texts.setdefault(search_text(question.text), question.id)
            queries = {text: (await model.embed_query(text)).values for text in texts}
        except EmbeddingError as exc:
            logger.error("No se vectorizaron las preguntas: %s", exc)
            return 1
    fixture = CorpusFixture(model=name, norms=corpus, queries=queries)
    args.output.write_bytes(to_json(fixture, texts).encode("utf-8"))
    fragments = sum(len(norm.fragments) for norm in corpus)
    logger.info(
        "Fixture en %s: %d normas, %d fragmentos y %d preguntas con %s",
        args.output,
        len(corpus),
        fragments,
        len(queries),
        name,
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Genera el fixture de la evaluación.")
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("--output", type=Path, default=DEFAULT_FIXTURE)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    return asyncio.run(run(args, get_settings()), loop_factory=loop_factory_for(sys.platform))


if __name__ == "__main__":
    sys.exit(main())
