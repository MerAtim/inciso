"""Fragmentos de una norma: la unidad que se busca y se cita.

La unidad natural es el artículo (o la sección de un anexo). Un artículo largo se parte por
incisos y cada parte repite el encabezado del artículo, para que ningún fragmento quede sin
el contexto que le da sentido.
"""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass

from inciso.normativa.domain.norm import Amendment, NormReference

# Tamaño máximo orientativo de un fragmento, en caracteres (unas 500 palabras). Es un punto de
# partida: el valor definitivo se decide con el set de evaluación (ADR-0005).
DEFAULT_MAX_CHARS = 2000


@dataclass(frozen=True, slots=True)
class Paragraph:
    text: str
    # Etiqueta de inciso o punto con que empieza el párrafo ("a)", "1."), si tiene.
    label: str | None = None


@dataclass(frozen=True, slots=True)
class Provision:
    """Unidad normativa: un artículo, o una sección de un anexo."""

    label: str
    headings: tuple[str, ...]
    paragraphs: tuple[Paragraph, ...]
    amendments: tuple[Amendment, ...] = ()
    annex: str | None = None
    # Una disposición derogada se conserva para poder decir que lo está, pero no se busca.
    in_force: bool = True

    @property
    def text(self) -> str:
        return "\n".join(paragraph.text for paragraph in self.paragraphs)


@dataclass(frozen=True, slots=True)
class Fragment:
    norm: NormReference
    position: int
    provision: str
    annex: str | None
    incisos: tuple[str, ...]
    headings: tuple[str, ...]
    text: str
    amendments: tuple[Amendment, ...]
    in_force: bool = True

    @property
    def text_sha256(self) -> str:
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()

    @property
    def citation(self) -> str:
        """Cita legible, por ejemplo: RG 4291/2018, Artículo 8°, incisos a) a c)."""
        parts = [self.norm.short_name]
        if self.annex is not None:
            parts.append(self.annex)
        parts.append(self.provision)
        if self.incisos:
            # Las letras son incisos y los números, puntos.
            kind = "inciso" if self.incisos[0][0].isalpha() else "punto"
            if len(self.incisos) == 1:
                parts.append(f"{kind} {self.incisos[0]}")
            elif len(self.incisos) == 2:  # noqa: PLR2004
                parts.append(f"{kind}s {self.incisos[0]} y {self.incisos[1]}")
            else:
                parts.append(f"{kind}s {self.incisos[0]} a {self.incisos[-1]}")
        return ", ".join(parts)


def _top_level_kind(paragraphs: Sequence[Paragraph]) -> bool | None:
    """True si los incisos de primer nivel son letras, False si son números, None si no hay."""
    for paragraph in paragraphs:
        if paragraph.label is not None:
            return paragraph.label[0].isalpha()
    return None


def _value(label: str) -> int | None:
    """Posición de una etiqueta en su secuencia: a) es 1, b) es 2; 3. es 3."""
    body = label.rstrip(").")
    if body.isdigit():
        return int(body)
    if len(body) == 1 and "a" <= body <= "z":
        return ord(body) - ord("a") + 1
    return None


def _units(paragraphs: Sequence[Paragraph]) -> tuple[list[Paragraph], list[list[Paragraph]]]:
    """Separa el encabezado del artículo y agrupa cada inciso de primer nivel con lo que le
    sigue (sus puntos y párrafos), hasta el próximo inciso del mismo nivel.

    Un inciso es de primer nivel si continúa la secuencia principal (a, b, c o 1, 2, 3). Así
    una lista anidada del mismo tipo (los puntos 1 a 6 dentro de un punto 1) no se confunde
    con la principal: si un número podría seguir las dos, sigue a la anidada, que es la más
    cercana.
    """
    letters = _top_level_kind(paragraphs)
    lead: list[Paragraph] = []
    units: list[list[Paragraph]] = []
    last_top = 0
    nested_next: int | None = None
    for paragraph in paragraphs:
        top = False
        if paragraph.label is not None and paragraph.label[0].isalpha() == letters:
            value = _value(paragraph.label)
            # La primera etiqueta abre la secuencia aunque no sea a) o 1.: una sección de un
            # anexo puede seguir la numeración de la anterior.
            follows = value == last_top + 1 if units else True
            if value is not None and follows and value != nested_next:
                top, last_top, nested_next = True, value, None
            elif value is not None and units:
                nested_next = value + 1
        if top:
            units.append([paragraph])
        elif units:
            units[-1].append(paragraph)
        else:
            lead.append(paragraph)
    return lead, units


def _size(paragraphs: Sequence[Paragraph]) -> int:
    return sum(len(paragraph.text) + 1 for paragraph in paragraphs)


def _pieces(unit: list[Paragraph], budget: int) -> list[list[Paragraph]]:
    """Un inciso que solo ya excede el tamaño se parte entre sus párrafos; cada parte repite
    el primer párrafo del inciso, que dice de qué trata."""
    if _size(unit) <= budget or len(unit) == 1:
        return [unit]
    head, rest = unit[0], unit[1:]
    pieces: list[list[Paragraph]] = [[head]]
    for paragraph in rest:
        if len(pieces[-1]) > 1 and _size(pieces[-1]) + _size([paragraph]) > budget:
            pieces.append([head])
        pieces[-1].append(paragraph)
    return pieces


def split_provision(provision: Provision, max_chars: int) -> list[tuple[tuple[str, ...], str]]:
    """Parte una disposición en textos de hasta `max_chars` (orientativo), cortando entre
    incisos. Devuelve, para cada parte, sus incisos de primer nivel y su texto."""
    if _size(provision.paragraphs) <= max_chars:
        return [((), provision.text)]
    lead, units = _units(provision.paragraphs)
    if not units:
        # Sin incisos no hay dónde cortar sin romper el sentido: queda entero.
        return [((), provision.text)]
    # El encabezado se repite en cada parte para dar contexto, salvo que sea tan largo que
    # multiplicaría las partes: entonces va solo en la primera y después, su primer párrafo.
    context = lead if _size(lead) <= max_chars // 2 else lead[:1]
    budget = max(max_chars - _size(context), 1)
    chunks: list[list[list[Paragraph]]] = [[]]
    for unit in (piece for whole in units for piece in _pieces(whole, budget)):
        if chunks[-1] and _size([p for u in chunks[-1] for p in u]) + _size(unit) > budget:
            chunks.append([])
        chunks[-1].append(unit)
    parts: list[tuple[tuple[str, ...], str]] = []
    if context is not lead:
        parts.append(((), "\n".join(paragraph.text for paragraph in lead)))
    for chunk in chunks:
        labels = tuple(dict.fromkeys(unit[0].label for unit in chunk if unit[0].label is not None))
        paragraphs = [*context, *(paragraph for unit in chunk for paragraph in unit)]
        parts.append((labels, "\n".join(paragraph.text for paragraph in paragraphs)))
    return parts


def embedding_text(headings: Sequence[str], text: str) -> str:
    """Texto que se convierte en vector: los títulos del capítulo delante del texto. Suelen
    nombrar el tema que el artículo no repite, como "COMPROBANTES CLASE C" (ADR-0008)."""
    return "\n".join([*headings, text])


def build_fragments(
    norm: NormReference,
    provisions: Sequence[Provision],
    *,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> list[Fragment]:
    if max_chars <= 0:
        msg = "max_chars debe ser positivo"
        raise ValueError(msg)
    fragments: list[Fragment] = []
    for provision in provisions:
        for incisos, text in split_provision(provision, max_chars):
            fragments.append(
                Fragment(
                    norm=norm,
                    position=len(fragments),
                    provision=provision.label,
                    annex=provision.annex,
                    incisos=incisos,
                    headings=provision.headings,
                    text=text,
                    amendments=provision.amendments,
                    in_force=provision.in_force,
                )
            )
    return fragments


def fragments_sha256(fragments: Sequence[Fragment]) -> str:
    """Huella de una lista de fragmentos: cambia si cambia el texto o cualquier dato de la cita.

    Sirve para saber si hay que reemplazar los fragmentos de una norma ya guardada, aunque su
    texto sea el mismo (por ejemplo, porque mejoró la forma de dividirla).
    """
    canonical = [
        {
            "position": fragment.position,
            "provision": fragment.provision,
            "annex": fragment.annex,
            "incisos": list(fragment.incisos),
            "headings": list(fragment.headings),
            "text": fragment.text,
            "in_force": fragment.in_force,
            "amendments": [
                [amendment.norm, amendment.published_on.isoformat()]
                for amendment in fragment.amendments
            ],
        }
        for fragment in fragments
    ]
    serialized = json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()
