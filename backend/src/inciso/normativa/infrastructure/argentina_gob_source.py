"""Adaptador: texto actualizado de cada norma en el portal de normativa de argentina.gob.ar.

Reglas de uso (ADR-0006):
* Se respeta el robots.txt del sitio: si prohíbe la página, no se descarga.
* Un pedido cada `min_interval_seconds` como mínimo, o más si el robots.txt pide más.
* Cada respuesta se valida: es HTML, no excede el tamaño máximo y es la norma pedida.
"""

import asyncio
import html
import json
import re
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime
from typing import Any
from urllib.robotparser import RobotFileParser

import httpx2

from inciso.normativa.application.download_corpus import NormSourceError
from inciso.normativa.domain.norm import Amendment, DownloadedNorm, NormReference

BASE_URL = "https://www.argentina.gob.ar"
ROBOTS_PATH = "/robots.txt"
MAX_CONTENT_BYTES = 5 * 1024 * 1024

_JSON_LD = re.compile(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', re.S)
_TITLE = re.compile(r"<title>(.*?)</title>", re.S)
_TAG = re.compile(r"<[^>]+>")
_NON_TEXT = re.compile(r"<(script|style)\b.*?</\1>", re.S | re.I)
_SPACES = re.compile(r"\s+")
# Nota de InfoLEG en cada parte modificada, por ejemplo: Cuadro sustituido por art. 1° inc. a)
# de la Resolución General N° 5866/2026 [...] B.O. 29/6/2026. Las notas pueden tener paréntesis
# adentro, así que no se delimitan por paréntesis: se busca el verbo, la norma y su fecha, sin
# cruzar a otra norma en el medio (para no juntar una norma con la fecha de otra).
_NOT_ANOTHER_NORM = r"(?:(?!Resoluci[óo]n).)"
_NOTE = re.compile(
    r"(?:sustituid|incorporad|derogad|modificad|reemplazad)[oa]s?\s+por\b"
    rf"{_NOT_ANOTHER_NORM}{{0,80}}?"
    r"Resoluci[óo]n (?P<general>General )?(?:Conjunta )?N[°º]\s*(?P<number>[\d.]+)/(?P<year>\d{4})"
    rf"{_NOT_ANOTHER_NORM}{{0,200}}?"
    r"B\.\s?O\.\s*(?P<day>\d{1,2})/(?P<month>\d{1,2})/(?P<published>\d{4})",
    re.S,
)

type Sleep = Callable[[float], Awaitable[None]]
type Clock = Callable[[], float]


def norm_url(reference: NormReference) -> str:
    return f"{BASE_URL}/normativa/nacional/norma-{reference.portal_id}/actualizacion"


def extract_text(page: str) -> str:
    """Texto visible de la página, sin scripts ni estilos y con los espacios normalizados."""
    visible = _TAG.sub(" ", _NON_TEXT.sub(" ", page))
    return _SPACES.sub(" ", html.unescape(visible)).strip()


def last_amendment(page: str) -> Amendment | None:
    """La modificatoria más reciente según las notas de la fuente, o None si no hay notas."""
    text = extract_text(page)
    found: list[Amendment] = []
    for note in _NOTE.finditer(text):
        try:
            published_on = date(int(note["published"]), int(note["month"]), int(note["day"]))
        except ValueError:
            continue
        kind = "RG" if note["general"] else "Resolución"
        number = note["number"].replace(".", "")
        found.append(Amendment(norm=f"{kind} {number}/{note['year']}", published_on=published_on))
    return max(found, key=lambda amendment: amendment.published_on, default=None)


def _legislation_identifier(page: str) -> str | None:
    for block in _JSON_LD.finditer(page):
        try:
            data: Any = json.loads(block.group(1))
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("@type") == "Legislation":
            identifier = data.get("legislationIdentifier")
            return identifier if isinstance(identifier, str) else None
    return None


def validate_page(reference: NormReference, page: str) -> None:
    """Falla si la página no es el texto actualizado de la norma pedida."""
    title = _TITLE.search(page)
    if title is None or "TEXTO ACTUALIZADO" not in title.group(1):
        msg = f"{reference.short_name}: la página no es un texto actualizado"
        raise NormSourceError(msg)
    identifier = _legislation_identifier(page)
    expected = f"{reference.number}/{reference.year}"
    if identifier is None or not identifier.endswith(f" {expected}"):
        msg = f"{reference.short_name}: la página corresponde a {identifier!r}, no a {expected}"
        raise NormSourceError(msg)


class ArgentinaGobNormSource:
    def __init__(
        self,
        client: httpx2.AsyncClient,
        *,
        user_agent: str,
        min_interval_seconds: float = 10.0,
        sleep: Sleep = asyncio.sleep,
        clock: Clock = time.monotonic,
    ) -> None:
        self._client = client
        self._user_agent = user_agent
        self._min_interval = min_interval_seconds
        self._sleep = sleep
        self._clock = clock
        self._robots: RobotFileParser | None = None
        self._last_request: float | None = None

    async def fetch(self, reference: NormReference) -> DownloadedNorm:
        robots = await self._load_robots()
        url = norm_url(reference)
        if not robots.can_fetch(self._user_agent, url):
            msg = f"{reference.short_name}: el robots.txt del sitio prohíbe descargar {url}"
            raise NormSourceError(msg)
        content = await self._get(url, what=reference.short_name)
        try:
            page = content.decode("utf-8")
        except UnicodeDecodeError as exc:
            msg = f"{reference.short_name}: la página no está en UTF-8"
            raise NormSourceError(msg) from exc
        validate_page(reference, page)
        return DownloadedNorm(
            reference=reference,
            source_url=url,
            retrieved_at=datetime.now(UTC),
            content=content,
            text=extract_text(page),
            last_amendment=last_amendment(page),
        )

    async def _load_robots(self) -> RobotFileParser:
        if self._robots is None:
            # Seguro por defecto: sin robots.txt legible no se descarga nada.
            content = await self._get(
                f"{BASE_URL}{ROBOTS_PATH}", what="robots.txt", expect_html=False
            )
            robots = RobotFileParser()
            robots.parse(content.decode("utf-8", errors="replace").splitlines())
            delay = robots.crawl_delay(self._user_agent)
            if delay is not None:
                self._min_interval = max(self._min_interval, float(delay))
            self._robots = robots
        return self._robots

    async def _wait_turn(self) -> None:
        if self._last_request is not None:
            remaining = self._min_interval - (self._clock() - self._last_request)
            if remaining > 0:
                await self._sleep(remaining)
        self._last_request = self._clock()

    async def _get(self, url: str, *, what: str, expect_html: bool = True) -> bytes:
        await self._wait_turn()
        headers = {"User-Agent": self._user_agent}
        try:
            async with self._client.stream("GET", url, headers=headers) as response:
                if response.status_code != httpx2.codes.OK:
                    msg = f"{what}: el sitio respondió {response.status_code} en {url}"
                    raise NormSourceError(msg)
                content_type = response.headers.get("content-type", "")
                if expect_html and not content_type.startswith("text/html"):
                    msg = f"{what}: se esperaba HTML y llegó {content_type!r}"
                    raise NormSourceError(msg)
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_CONTENT_BYTES:
                        msg = f"{what}: la respuesta supera {MAX_CONTENT_BYTES} bytes"
                        raise NormSourceError(msg)
        except httpx2.HTTPError as exc:
            msg = f"{what}: falló la conexión con {url} ({type(exc).__name__})"
            raise NormSourceError(msg) from exc
        return bytes(body)
