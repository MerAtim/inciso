"""Comando: compara modelos de vectores con el set de evaluación (ADR-0005).

Necesita Ollama corriendo con los modelos descargados y una descarga previa del corpus.
No usa la base: la búsqueda se hace en memoria.

Uso, desde backend/:
  uv run python -m inciso.compare_embeddings --model bge-m3 --model embeddinggemma
"""

import argparse
import asyncio
import json
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

import httpx2

from inciso.config import Settings, get_settings
from inciso.evaluation.application.evaluate_retrieval import (
    DocumentText,
    EvaluateRetrieval,
    RetrievalRun,
    text_only,
    with_headings,
)
from inciso.evaluation.domain.question import Question
from inciso.evaluation.infrastructure.question_file import load_questions
from inciso.evaluation.infrastructure.retrieval_report import metrics_table, question_details
from inciso.normativa.application.download_corpus import NormSource, NormSourceError
from inciso.normativa.application.embedding_model import EmbeddingError, EmbeddingModel
from inciso.normativa.application.ingest_corpus import ProvisionParser
from inciso.normativa.domain.fragment import Fragment, build_fragments
from inciso.normativa.infrastructure.corpus_manifest import load_manifest
from inciso.normativa.infrastructure.file_store import FileSystemNormSource
from inciso.normativa.infrastructure.infoleg_parser import InfolegProvisionParser
from inciso.normativa.infrastructure.ollama_embedding_model import (
    OllamaEmbeddingModel,
    prefixes_for,
)

logger = logging.getLogger("inciso.compare_embeddings")

DEFAULT_QUESTIONS = Path("evaluation/questions.toml")
DEFAULT_CORPUS = Path("../data/corpus")
DEFAULT_K = 5


async def load_fragments(
    source: NormSource, parser: ProvisionParser | None = None
) -> list[Fragment]:
    parser = parser or InfolegProvisionParser()
    fragments: list[Fragment] = []
    for reference in load_manifest():
        norm = await source.fetch(reference)
        fragments.extend(build_fragments(reference, parser.parse(norm)))
    return fragments


async def compare(
    models: Sequence[EmbeddingModel],
    fragments: Sequence[Fragment],
    questions: Sequence[Question],
    *,
    document_text: DocumentText = with_headings,
) -> list[RetrievalRun]:
    runs = []
    for model in models:
        logger.info("Calculando vectores con %s...", model.name)
        runs.append(
            await EvaluateRetrieval(model, document_text=document_text).execute(
                fragments, questions
            )
        )
    return runs


def report(runs: Sequence[RetrievalRun], *, k: int) -> str:
    """Tabla en Markdown, lista para copiar en el ADR."""
    lines = [metrics_table([(run.model, run.results) for run in runs], k=k, label="Modelo")]
    lines.append("")
    lines.append("| Modelo | Vectores del corpus (s) | Preguntas (s) |")
    lines.append("|---|---|---|")
    lines.extend(
        f"| {run.model} | {run.documents_seconds:.1f} | {run.queries_seconds:.1f} |" for run in runs
    )
    return "\n".join(lines)


def details(runs: Sequence[RetrievalRun], *, k: int) -> dict[str, list[dict[str, object]]]:
    """Por modelo, el detalle de cada pregunta."""
    return {run.model: question_details(run.results, k=k) for run in runs}


async def run(
    args: argparse.Namespace,
    settings: Settings,
    *,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> int:
    questions = load_questions(args.questions)
    try:
        fragments = await load_fragments(FileSystemNormSource(args.from_dir))
    except NormSourceError as exc:
        logger.error("No se pudo leer el corpus: %s", exc)
        return 1
    document_text = text_only if args.no_headings else with_headings
    async with httpx2.AsyncClient(base_url=str(settings.ollama_url), transport=transport) as client:
        models = [OllamaEmbeddingModel(client, m, prefixes=prefixes_for(m)) for m in args.model]
        try:
            runs = await compare(models, fragments, questions, document_text=document_text)
        except EmbeddingError as exc:
            logger.error("No se completó la comparación: %s", exc)
            return 1
    print(report(runs, k=args.k))  # noqa: T201  # la tabla es la salida del comando
    if args.details is not None:
        text = json.dumps(details(runs, k=args.k), ensure_ascii=False, indent=2)
        args.details.write_text(text + "\n", encoding="utf-8")
        logger.info("Detalle por pregunta en %s", args.details)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compara modelos de vectores de Inciso.")
    parser.add_argument("--model", action="append", required=True, help="modelo de Ollama")
    parser.add_argument("--from-dir", type=Path, default=DEFAULT_CORPUS)
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("-k", type=int, default=DEFAULT_K, help="puestos que cuentan como acierto")
    parser.add_argument(
        "--no-headings", action="store_true", help="vectoriza el texto sin los títulos"
    )
    parser.add_argument("--details", type=Path, default=None, help="JSON con cada pregunta")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx2").setLevel(logging.WARNING)  # un renglón por pedido es ruido
    return asyncio.run(run(args, get_settings()))


if __name__ == "__main__":
    sys.exit(main())
