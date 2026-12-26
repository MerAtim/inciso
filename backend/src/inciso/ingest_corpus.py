"""Comando: descarga, divide y guarda el corpus de normativa en la base (sin duplicar).

Uso, desde backend/:
  uv run python -m inciso.ingest_corpus                       # descarga de argentina.gob.ar
  uv run python -m inciso.ingest_corpus --from-dir ../data/corpus   # usa una descarga previa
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
from inciso.download_corpus import USER_AGENT
from inciso.normativa.application.download_corpus import NormSource, NormSourceError
from inciso.normativa.application.ingest_corpus import (
    IngestCorpus,
    NormRepository,
    ProvisionParser,
)
from inciso.normativa.infrastructure.argentina_gob_source import BASE_URL, ArgentinaGobNormSource
from inciso.normativa.infrastructure.corpus_manifest import load_manifest
from inciso.normativa.infrastructure.file_store import FileSystemNormSource
from inciso.normativa.infrastructure.infoleg_parser import InfolegProvisionParser
from inciso.normativa.infrastructure.sql_norm_repository import SqlAlchemyNormRepository

logger = logging.getLogger("inciso.ingest_corpus")


async def ingest(
    source: NormSource,
    repository: NormRepository,
    parser: ProvisionParser | None = None,
) -> int:
    use_case = IngestCorpus(source, parser or InfolegProvisionParser(), repository)
    try:
        results = await use_case.execute(load_manifest())
    except NormSourceError as exc:
        logger.error("No se ingirió el corpus: %s", exc)
        return 1
    for result in results:
        logger.info("%s: %s, %d fragmentos", result.short_name, result.outcome, result.fragments)
    return 0


async def run(from_dir: Path | None, settings: Settings) -> int:
    engine = create_async_engine(settings.database_url.get_secret_value())
    repository = SqlAlchemyNormRepository(engine)
    try:
        if from_dir is not None:
            return await ingest(FileSystemNormSource(from_dir), repository)
        async with httpx2.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
            return await ingest(ArgentinaGobNormSource(client, user_agent=USER_AGENT), repository)
    finally:
        await engine.dispose()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingiere el corpus de normativa de Inciso.")
    parser.add_argument(
        "--from-dir",
        type=Path,
        default=None,
        help="usar una descarga previa de inciso.download_corpus en vez de la red",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    return asyncio.run(
        run(args.from_dir, get_settings()), loop_factory=loop_factory_for(sys.platform)
    )


if __name__ == "__main__":
    sys.exit(main())
