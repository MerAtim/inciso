import pytest

from inciso.normativa.application.download_corpus import NormSourceError
from inciso.normativa.application.ingest_corpus import IngestCorpus, IngestOutcome
from tests.ingest_fakes import FakeParser, FakeRepository, FakeSource
from tests.normativa_pages import RG_4290, RG_4291

pytestmark = pytest.mark.anyio


async def test_fetches_parses_and_saves_every_norm_at_once() -> None:
    source, repository = FakeSource(), FakeRepository()

    results = await IngestCorpus(source, FakeParser(), repository).execute([RG_4291, RG_4290])

    assert source.fetched == [RG_4291, RG_4290]
    assert len(repository.saved) == 1
    (batch,) = repository.saved
    assert [parsed.norm.reference for parsed in batch] == [RG_4291, RG_4290]
    assert batch[0].fragments[0].citation == "RG 4291/2018, Artículo 1°"
    assert [result.outcome for result in results] == [IngestOutcome.NEW, IngestOutcome.NEW]


async def test_saves_nothing_when_a_norm_cannot_be_fetched() -> None:
    repository = FakeRepository()
    use_case = IngestCorpus(FakeSource(failing=RG_4290), FakeParser(), repository)

    with pytest.raises(NormSourceError, match="falla simulada"):
        await use_case.execute([RG_4291, RG_4290])

    assert repository.saved == []


async def test_a_norm_without_articles_stops_the_ingestion() -> None:
    repository = FakeRepository()
    use_case = IngestCorpus(FakeSource(), FakeParser(empty=RG_4290), repository)

    with pytest.raises(NormSourceError, match="ningún artículo"):
        await use_case.execute([RG_4291, RG_4290])

    assert repository.saved == []


async def test_rejects_an_empty_corpus() -> None:
    with pytest.raises(NormSourceError, match="vacío"):
        await IngestCorpus(FakeSource(), FakeParser(), FakeRepository()).execute([])
