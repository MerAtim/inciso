import json
from pathlib import Path

import httpx2
import pytest

from inciso import download_corpus
from inciso.normativa.infrastructure.file_store import INDEX_NAME
from tests.normativa_pages import ROBOTS_ALLOWING, page

HTML = {"content-type": "text/html; charset=utf-8"}
IDENTIFIERS = {
    313088: "Resolución GENERAL 4291/2018",
    313087: "Resolución GENERAL 4290/2018",
    81316: "Resolución GENERAL 1415/2003",
    317926: "Resolución GENERAL 4367/2018",
}


def _site(request: httpx2.Request) -> httpx2.Response:
    if request.url.path == "/robots.txt":
        return httpx2.Response(200, text=ROBOTS_ALLOWING.replace("Crawl-delay: 10\n", ""))
    portal_id = int(request.url.path.split("norma-")[1].split("/")[0])
    return httpx2.Response(200, text=page(IDENTIFIERS[portal_id]), headers=HTML)


@pytest.mark.anyio
async def test_run_downloads_the_whole_corpus(tmp_path: Path) -> None:
    transport = httpx2.MockTransport(_site)

    code = await download_corpus.run(tmp_path, transport=transport, min_interval_seconds=0)

    assert code == 0
    index = json.loads((tmp_path / INDEX_NAME).read_text(encoding="utf-8"))
    assert len(index["norms"]) == 4


@pytest.mark.anyio
async def test_run_fails_loudly_and_saves_nothing(tmp_path: Path) -> None:
    transport = httpx2.MockTransport(lambda _: httpx2.Response(500))

    code = await download_corpus.run(tmp_path, transport=transport, min_interval_seconds=0)

    assert code == 1
    assert not (tmp_path / INDEX_NAME).exists()


def test_main_parses_the_output_option(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    received: list[Path] = []

    async def fake_run(output: Path) -> int:
        received.append(output)
        return 0

    monkeypatch.setattr(download_corpus, "run", fake_run)

    assert download_corpus.main(["--output", str(tmp_path)]) == 0
    assert received == [tmp_path]
