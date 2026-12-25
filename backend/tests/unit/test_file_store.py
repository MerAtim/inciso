import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from inciso.normativa.domain.norm import Amendment, DownloadedNorm
from inciso.normativa.infrastructure.file_store import INDEX_NAME, FileSystemNormStore
from tests.normativa_pages import RG_4290, RG_4291

pytestmark = pytest.mark.anyio


def _norm(reference: object, content: bytes, amendment: Amendment | None) -> DownloadedNorm:
    return DownloadedNorm(
        reference=reference,  # type: ignore[arg-type]
        source_url="https://example.test",
        retrieved_at=datetime(2026, 12, 25, 12, tzinfo=UTC),
        content=content,
        text=content.decode(),
        last_amendment=amendment,
    )


async def test_saves_each_norm_and_a_sorted_index(tmp_path: Path) -> None:
    amendment = Amendment(norm="RG 5893/2026", published_on=date(2026, 8, 31))
    norms = [_norm(RG_4291, b"<html>4291</html>", amendment), _norm(RG_4290, b"4290", None)]
    root = tmp_path / "corpus"

    await FileSystemNormStore(root).save(norms)

    assert (root / "313088.html").read_bytes() == b"<html>4291</html>"
    index = json.loads((root / INDEX_NAME).read_text(encoding="utf-8"))
    assert [entry["portal_id"] for entry in index["norms"]] == [313087, 313088]
    assert index["norms"][1]["last_amendment"] == {
        "norm": "RG 5893/2026",
        "published_on": "2026-08-31",
    }
    assert index["norms"][0]["last_amendment"] is None
    assert index["norms"][1]["text_sha256"] == norms[0].text_sha256
    assert "Boletín Oficial" in index["source"]
    assert not list(root.glob("*.tmp"))
