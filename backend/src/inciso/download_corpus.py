"""Comando: descarga el corpus de normativa (ADR-0006).

Uso, desde backend/:  uv run python -m inciso.download_corpus [--output ../data/corpus]
"""

import argparse
import asyncio
import logging
import sys
from collections.abc import Sequence
from importlib.metadata import version
from pathlib import Path

import httpx2

from inciso.normativa.application.download_corpus import DownloadCorpus, NormSourceError
from inciso.normativa.infrastructure.argentina_gob_source import BASE_URL, ArgentinaGobNormSource
from inciso.normativa.infrastructure.corpus_manifest import load_manifest
from inciso.normativa.infrastructure.file_store import FileSystemNormStore

logger = logging.getLogger("inciso.download_corpus")

DEFAULT_OUTPUT = Path("../data/corpus")
# Identifica al proyecto ante el sitio, sin datos de ninguna persona.
USER_AGENT = f"Inciso/{version('inciso')} (asistente de normativa; descarga respetuosa)"


async def run(
    output: Path,
    *,
    transport: httpx2.AsyncBaseTransport | None = None,
    min_interval_seconds: float = 10.0,
) -> int:
    """`transport` e intervalo se reemplazan solo en tests, para no tocar la red ni esperar."""
    references = load_manifest()
    async with httpx2.AsyncClient(base_url=BASE_URL, timeout=30.0, transport=transport) as client:
        source = ArgentinaGobNormSource(
            client, user_agent=USER_AGENT, min_interval_seconds=min_interval_seconds
        )
        try:
            norms = await DownloadCorpus(source, FileSystemNormStore(output)).execute(references)
        except NormSourceError as exc:
            logger.error("No se descargó el corpus: %s", exc)
            return 1
    for norm in norms:
        amendment = norm.last_amendment
        logger.info(
            "%s: %d bytes, última modificatoria %s",
            norm.reference.short_name,
            len(norm.content),
            "sin notas" if amendment is None else f"{amendment.norm} ({amendment.published_on})",
        )
    logger.info("Corpus guardado en %s", output)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Descarga el corpus de normativa de Inciso.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    return asyncio.run(run(args.output))


if __name__ == "__main__":
    sys.exit(main())
