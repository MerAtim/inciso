from pathlib import Path

import pytest

from inciso import ingest_corpus
from inciso.config import Settings
from tests.ingest_fakes import FakeParser, FakeRepository, FakeSource
from tests.normativa_pages import RG_4291

pytestmark = pytest.mark.anyio


async def test_ingest_reports_each_norm(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")

    code = await ingest_corpus.ingest(FakeSource(), FakeRepository(), FakeParser())

    assert code == 0
    assert "RG 4291/2018: nueva, 1 fragmentos" in caplog.text


async def test_ingest_fails_loudly(caplog: pytest.LogCaptureFixture) -> None:
    code = await ingest_corpus.ingest(FakeSource(failing=RG_4291), FakeRepository(), FakeParser())

    assert code == 1
    assert "No se ingirió el corpus" in caplog.text


async def test_run_from_dir_uses_the_downloaded_corpus(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> None:
    used: list[object] = []

    async def fake_ingest(source: object, repository: object) -> int:
        used.append(source)
        return 0

    monkeypatch.setattr(ingest_corpus, "ingest", fake_ingest)

    assert await ingest_corpus.run(tmp_path, settings) == 0
    assert type(used[0]).__name__ == "FileSystemNormSource"


async def test_run_without_dir_downloads(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    used: list[object] = []

    async def fake_ingest(source: object, repository: object) -> int:
        used.append(source)
        return 0

    monkeypatch.setattr(ingest_corpus, "ingest", fake_ingest)

    assert await ingest_corpus.run(None, settings) == 0
    assert type(used[0]).__name__ == "ArgentinaGobNormSource"


def test_main_parses_the_from_dir_option(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> None:
    received: list[Path | None] = []

    async def fake_run(from_dir: Path | None, _: Settings) -> int:
        received.append(from_dir)
        return 0

    monkeypatch.setattr(ingest_corpus, "run", fake_run)
    monkeypatch.setattr(ingest_corpus, "get_settings", lambda: settings)

    assert ingest_corpus.main(["--from-dir", str(tmp_path)]) == 0
    assert received == [tmp_path]
