"""Glosario de sinónimos fiscales (ADR-0020): traduce palabras de la calle a las de la norma
para la búsqueda por palabras. "monotributista" no aparece donde la norma dice "Régimen
Simplificado"; con el glosario, la búsqueda pide las dos."""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class GlossaryEntry:
    """street: cómo lo dice la gente. norm: cómo lo dice la norma. source: de qué pregunta o
    artículo sale la entrada, para revisarla."""

    street: tuple[str, ...]
    norm: tuple[str, ...]
    source: str

    def __post_init__(self) -> None:
        if not self.street or not self.norm or not self.source.strip():
            msg = "Cada entrada del glosario lleva palabras de la calle, de la norma y su origen"
            raise ValueError(msg)


@dataclass(frozen=True, slots=True)
class Glossary:
    entries: tuple[GlossaryEntry, ...] = ()

    def expand(self, text: str) -> str:
        """El texto con los términos de la norma de cada entrada que aparece, sin repetir. Una
        palabra cuenta entera ("cliente" no está en "clientela") y sin importar mayúsculas ni
        tildes."""
        folded = _fold(text)
        extra = [
            term
            for entry in self.entries
            if any(_contains(folded, word) for word in entry.street)
            for term in entry.norm
        ]
        return " ".join([text, *dict.fromkeys(extra)]) if extra else text

    def norm_terms(self) -> Sequence[str]:
        return [term for entry in self.entries for term in entry.norm]


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(char for char in decomposed if unicodedata.category(char) != "Mn")


def _contains(folded: str, word: str) -> bool:
    return re.search(rf"\b{re.escape(_fold(word))}\b", folded) is not None
