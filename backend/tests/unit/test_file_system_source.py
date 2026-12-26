import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from inciso.normativa.application.download_corpus import NormSourceError
from inciso.normativa.domain.norm import Amendment, DownloadedNorm
from inciso.normativa.infrastructure.file_store import (
    INDEX_NAME,
    FileSystemNormSource,
    FileSystemNormStore,
)
from inciso.normativa.infrastructure.infoleg_text import extract_text
from tests.normativa_pages import RG_4290, RG_4291, page

pytestmark = pytest.mark.anyio

AMENDMENT = Amendment(norm="RG 5893/2026", published_on=date(2026, 8, 31))


async def _store(root: Path) -> DownloadedNorm:
    content = page()
    norm = DownloadedNorm(
        reference=RG_4291,
        source_url="https://example.test/4291",
        retrieved_at=datetime(2026, 12, 25, 12, tzinfo=UTC),
        content=content.encode(),
        text=extract_text(content),
        last_amendment=AMENDMENT,
    )
    await FileSystemNormStore(root).save([norm])
    return norm


async def test_reads_back_what_the_download_saved(tmp_path: Path) -> None:
    saved = await _store(tmp_path)

    read = await FileSystemNormSource(tmp_path).fetch(RG_4291)

    assert read == saved


async def test_rejects_a_file_that_does_not_match_the_index(tmp_path: Path) -> None:
    await _store(tmp_path)
    (tmp_path / "313088.html").write_text(page(body="<p>Texto editado</p>"), encoding="utf-8")

    with pytest.raises(NormSourceError, match="huella"):
        await FileSystemNormSource(tmp_path).fetch(RG_4291)


async def test_rejects_a_norm_missing_from_the_download(tmp_path: Path) -> None:
    await _store(tmp_path)

    with pytest.raises(NormSourceError, match="corré la descarga"):
        await FileSystemNormSource(tmp_path).fetch(RG_4290)


async def test_rejects_a_missing_index(tmp_path: Path) -> None:
    with pytest.raises(NormSourceError, match="índice"):
        await FileSystemNormSource(tmp_path).fetch(RG_4291)


async def test_rejects_an_incomplete_entry(tmp_path: Path) -> None:
    await _store(tmp_path)
    index = json.loads((tmp_path / INDEX_NAME).read_text(encoding="utf-8"))
    del index["norms"][0]["retrieved_at"]
    (tmp_path / INDEX_NAME).write_text(json.dumps(index), encoding="utf-8")

    with pytest.raises(NormSourceError, match="incompleto"):
        await FileSystemNormSource(tmp_path).fetch(RG_4291)
