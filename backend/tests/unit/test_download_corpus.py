from collections.abc import Sequence
from datetime import UTC, datetime

import pytest

from inciso.normativa.application.download_corpus import DownloadCorpus, NormSourceError
from inciso.normativa.domain.norm import DownloadedNorm, NormReference
from tests.normativa_pages import RG_4290, RG_4291

pytestmark = pytest.mark.anyio


class FakeSource:
    def __init__(self, *, failing: NormReference | None = None) -> None:
        self.failing = failing
        self.fetched: list[NormReference] = []

    async def fetch(self, reference: NormReference) -> DownloadedNorm:
        if reference == self.failing:
            msg = f"{reference.short_name}: falla simulada"
            raise NormSourceError(msg)
        self.fetched.append(reference)
        return DownloadedNorm(
            reference=reference,
            source_url=f"https://example.test/{reference.portal_id}",
            retrieved_at=datetime(2026, 12, 25, tzinfo=UTC),
            content=reference.short_name.encode(),
            text=reference.short_name,
            last_amendment=None,
        )


class FakeStore:
    def __init__(self) -> None:
        self.saved: list[Sequence[DownloadedNorm]] = []

    async def save(self, norms: Sequence[DownloadedNorm]) -> None:
        self.saved.append(norms)


async def test_downloads_every_norm_in_order_and_saves_once() -> None:
    source, store = FakeSource(), FakeStore()

    norms = await DownloadCorpus(source, store).execute([RG_4291, RG_4290])

    assert source.fetched == [RG_4291, RG_4290]
    assert [norm.reference for norm in norms] == [RG_4291, RG_4290]
    assert store.saved == [norms]


async def test_saves_nothing_when_one_norm_fails() -> None:
    store = FakeStore()

    with pytest.raises(NormSourceError, match="falla simulada"):
        await DownloadCorpus(FakeSource(failing=RG_4290), store).execute([RG_4291, RG_4290])

    assert store.saved == []


@pytest.mark.parametrize(
    ("references", "message"),
    [([], "vacío"), ([RG_4291, RG_4291], "repite")],
    ids=["vacio", "repetida"],
)
async def test_rejects_invalid_corpus(references: list[NormReference], message: str) -> None:
    with pytest.raises(NormSourceError, match=message):
        await DownloadCorpus(FakeSource(), FakeStore()).execute(references)
