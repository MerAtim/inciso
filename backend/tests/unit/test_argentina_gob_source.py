from collections.abc import Callable
from datetime import date

import httpx2
import pytest

from inciso.normativa.application.download_corpus import NormSourceError
from inciso.normativa.domain.norm import Amendment
from inciso.normativa.infrastructure.argentina_gob_source import (
    BASE_URL,
    MAX_CONTENT_BYTES,
    ArgentinaGobNormSource,
    norm_url,
)
from inciso.normativa.infrastructure.infoleg_text import extract_text, last_amendment
from tests.normativa_pages import RG_4290, RG_4291, ROBOTS_ALLOWING, page

pytestmark = pytest.mark.anyio

USER_AGENT = "Inciso/test"
HTML = {"content-type": "text/html; charset=utf-8"}

type Handler = Callable[[httpx2.Request], httpx2.Response]


class Site:
    """Sitio simulado: robots.txt más una página por ruta. Registra cada pedido."""

    def __init__(self, pages: dict[str, httpx2.Response], robots: str = ROBOTS_ALLOWING) -> None:
        self.pages = pages
        self.robots = robots
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if request.url.path == "/robots.txt":
            return httpx2.Response(200, text=self.robots)
        return self.pages.get(request.url.path, httpx2.Response(404))


class FakeTime:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def _path(reference: object) -> str:
    return norm_url(reference).removeprefix(BASE_URL)  # type: ignore[arg-type]


def _source(handler: Handler, time: FakeTime | None = None) -> ArgentinaGobNormSource:
    time = time or FakeTime()
    client = httpx2.AsyncClient(base_url=BASE_URL, transport=httpx2.MockTransport(handler))
    return ArgentinaGobNormSource(
        client, user_agent=USER_AGENT, min_interval_seconds=1.0, sleep=time.sleep, clock=time.clock
    )


async def test_downloads_and_validates_the_consolidated_text() -> None:
    site = Site({_path(RG_4291): httpx2.Response(200, text=page(), headers=HTML)})

    norm = await _source(site).fetch(RG_4291)

    assert norm.reference == RG_4291
    assert norm.source_url == f"{BASE_URL}/normativa/nacional/norma-313088/actualizacion"
    assert norm.last_amendment == Amendment(norm="RG 5893/2026", published_on=date(2026, 8, 31))
    assert norm.retrieved_at.tzinfo is not None
    assert all(request.headers["user-agent"] == USER_AGENT for request in site.requests)


async def test_waits_the_crawl_delay_between_requests() -> None:
    site = Site(
        {
            _path(RG_4291): httpx2.Response(200, text=page(), headers=HTML),
            _path(RG_4290): httpx2.Response(
                200, text=page("Resolución GENERAL 4290/2018"), headers=HTML
            ),
        }
    )
    time = FakeTime()
    source = _source(site, time)

    await source.fetch(RG_4291)
    await source.fetch(RG_4290)

    # robots.txt pide 10 s, más que el mínimo de 1 s: entre los 3 pedidos se esperan 10 s.
    assert time.sleeps == [10.0, 10.0]
    assert [request.url.path for request in site.requests].count("/robots.txt") == 1


async def test_refuses_what_robots_txt_disallows() -> None:
    site = Site({}, robots="User-agent: *\nDisallow: /normativa\n")

    with pytest.raises(NormSourceError, match=r"robots\.txt"):
        await _source(site).fetch(RG_4291)

    assert [request.url.path for request in site.requests] == ["/robots.txt"]


async def test_refuses_everything_without_robots_txt() -> None:
    def handler(_: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(503)

    with pytest.raises(NormSourceError, match=r"robots\.txt: el sitio respondió 503"):
        await _source(handler).fetch(RG_4291)


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx2.Response(404), "respondió 404"),
        (httpx2.Response(301, headers={"location": "/otra"}), "respondió 301"),
        (httpx2.Response(200, text=page(), headers={"content-type": "application/pdf"}), "HTML"),
        (httpx2.Response(200, content=b"\xff\xfe", headers=HTML), "UTF-8"),
        (httpx2.Response(200, text=page(title="TEXTO ORIGINAL"), headers=HTML), "actualizado"),
        (
            httpx2.Response(200, text=page("Resolución GENERAL 14291/2018"), headers=HTML),
            "no a 4291/2018",
        ),
        (
            httpx2.Response(200, text=page().replace("ld+json", "x"), headers=HTML),
            "None",
        ),
        (
            httpx2.Response(200, content=b"x" * (MAX_CONTENT_BYTES + 1), headers=HTML),
            "supera",
        ),
    ],
    ids=[
        "404",
        "redireccion",
        "pdf",
        "no-utf8",
        "texto-original",
        "otra-norma",
        "sin-ld",
        "enorme",
    ],
)
async def test_rejects_invalid_responses(response: httpx2.Response, message: str) -> None:
    site = Site({_path(RG_4291): response})

    with pytest.raises(NormSourceError, match=message):
        await _source(site).fetch(RG_4291)


async def test_reports_connection_failures() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/robots.txt":
            return httpx2.Response(200, text=ROBOTS_ALLOWING)
        raise httpx2.ConnectError("sin red", request=request)

    with pytest.raises(NormSourceError, match="ConnectError"):
        await _source(handler).fetch(RG_4291)


def test_last_amendment_is_none_without_notes() -> None:
    assert last_amendment(page(body="<p>ARTÍCULO 1.- Sin cambios.</p>")) is None


def test_last_amendment_skips_incomplete_or_invalid_notes() -> None:
    body = (
        "(Inciso sustituido por la Resolución General N° 5000/2021, sin fecha)"
        "(Artículo derogado por Resolución General N° 5001/2021 B.O. 31/02/2021)"
        "(Artículo modificado por Resolución General N° 4.444/2019 B.O. 2/4/2019)"
    )

    assert last_amendment(page(body=body)) == Amendment(
        norm="RG 4444/2019", published_on=date(2019, 4, 2)
    )


def test_last_amendment_reads_notes_with_nested_parentheses() -> None:
    """Caso real de la RG 1415: la nota tiene un "inc. a)" adentro."""
    body = (
        "(Cuadro sustituido por art. 1º inc. a) de la Resolución General Nº 5866/2026 de la"
        " Agencia de Recaudación y Control Aduanero B.O. 29/6/2026. Vigencia: a partir del"
        " día 1 de julio de 2026.)"
        "(Punto sustituido por art. 2° pto. 1 de la Resolución N° 4313/2018 de la AFIP"
        " B.O. 24/9/2018.)"
    )

    assert last_amendment(page(body=body)) == Amendment(
        norm="RG 5866/2026", published_on=date(2026, 6, 29)
    )


def test_last_amendment_does_not_take_the_date_of_another_norm() -> None:
    body = (
        "(Artículo sustituido por la Resolución General N° 5000/2021, sin fecha;"
        " Resolución General N° 4100/2017 B.O. 1/1/2017)"
    )

    assert last_amendment(page(body=body)) is None


def test_text_ignores_scripts_that_change_on_every_request() -> None:
    first = page(body="<p>ARTÍCULO 1.-  Texto &amp; más.</p><script>window.ray='a1';</script>")
    second = page(body="<p>ARTÍCULO 1.- Texto &amp; más.</p><SCRIPT>window.ray='b2';</SCRIPT>")

    assert extract_text(first) == extract_text(second)
    assert "ARTÍCULO 1.- Texto & más." in extract_text(first)
    assert "ray" not in extract_text(first)
