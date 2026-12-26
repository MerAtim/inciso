"""Lectura del texto de InfoLEG: texto visible y notas de modificación."""

import html
import re
from datetime import date

from inciso.normativa.domain.norm import Amendment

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


def extract_text(page: str) -> str:
    """Texto visible de la página, sin scripts ni estilos y con los espacios normalizados."""
    visible = _TAG.sub(" ", _NON_TEXT.sub(" ", page))
    return _SPACES.sub(" ", html.unescape(visible)).strip()


def last_amendment(page: str) -> Amendment | None:
    """La modificatoria más reciente según las notas de la fuente, o None si no hay notas."""
    return latest(amendments_in(extract_text(page)))


def latest(amendments: list[Amendment]) -> Amendment | None:
    return max(amendments, key=lambda amendment: amendment.published_on, default=None)


def amendments_in(text: str) -> list[Amendment]:
    """Todas las modificatorias que nombran las notas de un texto, en orden de aparición."""
    found: list[Amendment] = []
    for note in _NOTE.finditer(text):
        try:
            published_on = date(int(note["published"]), int(note["month"]), int(note["day"]))
        except ValueError:
            continue
        kind = "RG" if note["general"] else "Resolución"
        number = note["number"].replace(".", "")
        found.append(Amendment(norm=f"{kind} {number}/{note['year']}", published_on=published_on))
    return found
