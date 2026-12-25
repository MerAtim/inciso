import hashlib
from datetime import UTC, datetime

import pytest

from inciso.normativa.domain.norm import DownloadedNorm, NormReference
from tests.normativa_pages import RG_4291


def test_reference_rejects_non_positive_ids() -> None:
    with pytest.raises(ValueError, match="positivos"):
        NormReference(short_name="RG 0/2018", number=0, year=2018, portal_id=1, topic="x")


def test_downloaded_norm_requires_timezone() -> None:
    with pytest.raises(ValueError, match="zona horaria"):
        DownloadedNorm(
            reference=RG_4291,
            source_url="https://example.test",
            retrieved_at=datetime(2026, 12, 25),  # noqa: DTZ001
            content=b"",
            text="",
            last_amendment=None,
        )


def test_text_sha256_identifies_the_text_not_the_html() -> None:
    norm = DownloadedNorm(
        reference=RG_4291,
        source_url="https://example.test",
        retrieved_at=datetime(2026, 12, 25, tzinfo=UTC),
        content=b"<p>texto</p>",
        text="texto",
        last_amendment=None,
    )

    assert norm.text_sha256 == hashlib.sha256(b"texto").hexdigest()
