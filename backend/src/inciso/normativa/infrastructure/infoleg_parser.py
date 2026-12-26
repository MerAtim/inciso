"""Lee la estructura del texto actualizado de InfoLEG: títulos, artículos, incisos y anexos.

Qué se descarta, a propósito:
* El preámbulo (visto, considerando, "por ello"): explica la norma pero no es normativo.
* La fórmula final ("comuníquese, publíquese..."), la firma y las marcas de publicación del
  Boletín Oficial, que no son contenido de la norma.
* El índice que algunas normas traen al final (se reconoce porque repite los nombres de los
  anexos ya leídos) y los "antecedentes normativos", que son el historial de cambios.
"""

import html
import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from inciso.normativa.application.download_corpus import NormSourceError
from inciso.normativa.domain.fragment import Paragraph, Provision
from inciso.normativa.domain.norm import Amendment, DownloadedNorm
from inciso.normativa.infrastructure.infoleg_text import amendments_in

BODY_START = "infoleg-norma-body"
BODY_END = "Acerca de esta norma"
MAX_HEADING_CHARS = 150

_NON_TEXT = re.compile(r"<(script|style)\b.*?</\1>", re.S | re.I)
_ROW = re.compile(r"<tr\b.*?</tr>", re.S | re.I)
_CELL = re.compile(r"<t[dh]\b.*?</t[dh]>", re.S | re.I)
_BLOCK_BREAK = re.compile(r"<br\s*/?>|</p>|</div>|</tr>|</li>|</h\d>|<p\b[^>]*>", re.I)
_TAG = re.compile(r"<[^>]+>")
_SPACES = re.compile(r"\s+")

_ARTICLE = re.compile(
    r"^(?:ART[ÍI]CULO|Art[íi]culo|Art\.)\s*(?P<number>\d+)\s*[°º]?\s*"
    r"(?P<suffix>bis|ter|quater|quinquies)?\s*\.?\s*[-\u2014\u2013]+"
)
_TITLE = re.compile(r"^T[ÍI]TULO\s+[IVXLC\d]+\b")
# La RG 1415 numera sus capítulos con letras: "CAPITULO D - EXCEPCION A LA ...".
_CHAPTER = re.compile(r"^CAP[ÍI]TULO\s+(?:[IVXLC\d]+|[A-Z])\b")
_LETTER_SECTION = re.compile(r"^[A-Z]\s?(?:-|\.)\s+\S")
_DASH_HEADING = re.compile(r"^-\s+\S")
_ANNEX = re.compile(r"^ANEXO\s+(?P<name>[IVXLC]+|[A-Z]|\d+)\b")
_LABEL = re.compile(r"^(?P<label>[a-zñ]{1,2}\)|\d{1,3}\.(?!\d)|\d{1,3}\))\s")
_NOTE_START = re.compile(r"^\(\s*Nota Infoleg", re.I)
_PUBLICATION_MARK = re.compile(r"^(?:e\.\s*\d{1,2}/\d{1,2}/\d{4}|NOTA:|IF-\d{4}-)")
_HISTORY = re.compile(r"^Antecedentes normativos\b", re.I)
# InfoLEG reemplaza el texto de un artículo derogado por una nota: "ARTÍCULO 27.- (Artículo
# derogado por art. 3° de la Resolución General N° 5866/2026 ...)".
_REPEALED = re.compile(r"^\S+\s*\d+[^(]{0,20}\(\s*Art[íi]culo\s+derogad[oa]\b")
_CLOSING = re.compile(r"\b(?:Comun[íi]quese|arch[íi]vese)\b", re.I)

_TITLE_LEVEL, _CHAPTER_LEVEL, _SECTION_LEVEL, _DASH_LEVEL = range(4)


def _clean(raw: str) -> str:
    return _SPACES.sub(" ", html.unescape(_TAG.sub(" ", raw))).strip()


def _row_as_line(row: re.Match[str]) -> str:
    """Una fila de tabla es un bloque, con las celdas separadas por |. Se arma antes de
    partir en bloques porque las celdas suelen tener párrafos <p> adentro."""
    cells = [text for cell in _CELL.findall(row.group()) if (text := _clean(cell))]
    return f"<br>{' | '.join(cells)}<br>"


def body_blocks(page: str) -> list[str]:
    """Bloques de texto del cuerpo de la norma, en orden, sin marcado."""
    start = page.find(BODY_START)
    end = page.find(BODY_END, start)
    if start < 0 or end < 0:
        msg = "La página no tiene el cuerpo de una norma de InfoLEG"
        raise ValueError(msg)
    body = _NON_TEXT.sub(" ", page[start:end])
    # El primer bloque arranca en medio de la etiqueta que contiene la marca de inicio.
    body = body[body.find(">") + 1 :]
    body = _ROW.sub(_row_as_line, body)
    blocks = []
    for raw in _BLOCK_BREAK.split(body):
        text = _clean(raw)
        if text:
            blocks.append(text)
    return blocks


def _is_note(text: str) -> bool:
    return text.startswith("(") and (bool(amendments_in(text)) or bool(_NOTE_START.match(text)))


def _is_repealed(paragraphs: Sequence[Paragraph]) -> bool:
    return len(paragraphs) == 1 and _REPEALED.match(paragraphs[0].text) is not None


def _mostly_upper(text: str) -> bool:
    """Nombre de título en mayúsculas, tolerando siglas como MiPyMEs."""
    letters = [char for char in text if char.isalpha()]
    return bool(letters) and sum(char.isupper() for char in letters) >= 0.8 * len(letters)


def _paragraph(text: str) -> Paragraph:
    label = _LABEL.match(text)
    return Paragraph(text=text, label=label["label"] if label else None)


@dataclass
class _Builder:
    provisions: list[Provision] = field(default_factory=list)
    headings: dict[int, str] = field(default_factory=dict)
    annex: str | None = None
    label: str | None = None
    provision_headings: tuple[str, ...] = ()
    paragraphs: list[Paragraph] = field(default_factory=list)
    amendments: list[Amendment] = field(default_factory=list)
    closed: bool = False
    seen_annexes: set[str] = field(default_factory=set)

    def name_heading(self, text: str) -> None:
        """Suma el nombre al título o capítulo que acaba de abrirse: TÍTULO I - RÉGIMEN..."""
        level = max(self.headings)
        self.headings[level] = f"{self.headings[level]} - {text}"

    def set_heading(self, level: int, text: str) -> None:
        self.flush()
        self.headings = {k: v for k, v in self.headings.items() if k < level}
        self.headings[level] = text

    def start(self, label: str) -> None:
        self.flush()
        self.label = label
        self.provision_headings = tuple(self.headings[k] for k in sorted(self.headings))

    def start_annex(self, name: str, text: str) -> None:
        self.flush()
        self.closed = False
        self.annex = f"Anexo {name}"
        self.seen_annexes.add(self.annex)
        self.headings = {_TITLE_LEVEL: text}
        self.start("Introducción")

    def add(self, text: str) -> None:
        self.paragraphs.append(_paragraph(text))
        if self.annex is None and _CLOSING.search(text):
            self.closed = True

    def flush(self) -> None:
        if self.label is not None and self.paragraphs:
            self.provisions.append(
                Provision(
                    label=self.label,
                    headings=self.provision_headings,
                    paragraphs=tuple(self.paragraphs),
                    amendments=tuple(dict.fromkeys(self.amendments)),
                    annex=self.annex,
                    in_force=not _is_repealed(self.paragraphs),
                )
            )
        self.label = None
        self.paragraphs = []
        self.amendments = []


def _next_content(blocks: Sequence[str], index: int) -> str | None:
    for text in blocks[index + 1 :]:
        if not _is_note(text):
            return text
    return None


def _heading_level(text: str, blocks: Sequence[str], index: int) -> int | None:
    """Nivel del encabezado que es el bloque, o None si es contenido."""
    # TÍTULO y CAPÍTULO son marcas explícitas: valen aunque el nombre sea largo.
    if _TITLE.match(text):
        return _TITLE_LEVEL
    if _CHAPTER.match(text):
        return _CHAPTER_LEVEL
    # La nota de modificación no cuenta para el largo: "B - (Capítulo derogado por ...)".
    if len(_without_note(text)) > MAX_HEADING_CHARS:
        return None
    if _LETTER_SECTION.match(text):
        return _SECTION_LEVEL
    if _DASH_HEADING.match(text):
        # Un subtítulo con guion precede a un artículo; si no, es un ítem del texto.
        # Limitación conocida: un ítem con guion que cierra un artículo y queda justo antes
        # del siguiente se toma como subtítulo de ese siguiente.
        following = _next_content(blocks, index)
        if following is not None and _ARTICLE.match(following):
            return _DASH_LEVEL
    return None


def _without_note(text: str) -> str:
    """Saca la nota de modificación pegada al final de un encabezado:
    "CAPITULO B - REMITOS . (Denominación del capítulo sustituido por ...)"."""
    start = text.find(" (")
    while start >= 0:
        if _is_note(text[start + 1 :]):
            return text[:start].rstrip(" .-")
        start = text.find(" (", start + 1)
    return text


def _is_bare_heading(text: str) -> bool:
    """Título o capítulo con su número solo: el nombre viene en el bloque siguiente."""
    return _TITLE.fullmatch(text) is not None or _CHAPTER.fullmatch(text) is not None


def _is_heading_name(text: str) -> bool:
    return _mostly_upper(text) and len(text) <= MAX_HEADING_CHARS and not _ARTICLE.match(text)


def _skipped(text: str, builder: _Builder) -> bool:
    return bool(
        _HISTORY.match(text)
        or _PUBLICATION_MARK.match(text)
        or (builder.closed and not _is_note(text))
    )


def _article_label(article: re.Match[str]) -> str:
    suffix = f" {article['suffix']}" if article["suffix"] else ""
    return f"Artículo {article['number']}°{suffix}"


def parse_provisions(page: str) -> list[Provision]:
    """Artículos y secciones de anexos de la norma, cada uno con sus notas de modificación."""
    blocks = body_blocks(page)
    builder = _Builder()
    expects_name = False
    for index, text in enumerate(blocks):
        if expects_name and _is_heading_name(text):
            builder.name_heading(text)
            expects_name = False
            continue
        expects_name = False
        annex = _ANNEX.match(text)
        if annex and len(text) <= MAX_HEADING_CHARS:
            if f"Anexo {annex['name']}" in builder.seen_annexes:
                break  # empieza el índice final
            builder.start_annex(annex["name"], text)
        elif _skipped(text, builder):
            continue
        elif _is_note(text):
            if builder.label is not None:
                builder.amendments.extend(amendments_in(text))
        elif article := _ARTICLE.match(text):
            builder.start(_article_label(article))
            builder.add(text)
        elif (level := _heading_level(text, blocks, index)) is not None:
            if level == _SECTION_LEVEL and builder.annex is not None:
                builder.start(text)  # en un anexo, cada sección es una unidad
            else:
                builder.set_heading(level, _without_note(text))
                expects_name = _is_bare_heading(text)
        elif builder.label is not None:  # antes del primer artículo es preámbulo
            builder.add(text)
    builder.flush()
    return builder.provisions


class InfolegProvisionParser:
    """Adaptador del puerto ProvisionParser para el texto actualizado de InfoLEG."""

    def parse(self, norm: DownloadedNorm) -> list[Provision]:
        try:
            return parse_provisions(norm.content.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            msg = f"{norm.reference.short_name}: {exc}"
            raise NormSourceError(msg) from exc
