"""Normas del corpus y su versión descargada. Python puro, sin dependencias externas."""

import hashlib
from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True, slots=True)
class NormReference:
    """Una norma del corpus: qué es y dónde está en el portal de normativa."""

    short_name: str
    number: int
    year: int
    portal_id: int
    topic: str

    def __post_init__(self) -> None:
        if self.number <= 0 or self.portal_id <= 0:
            msg = f"{self.short_name}: número e id del portal deben ser positivos"
            raise ValueError(msg)


@dataclass(frozen=True, slots=True)
class Amendment:
    """Norma que modificó el texto, según la nota que la fuente deja en la parte modificada."""

    norm: str
    published_on: date


@dataclass(frozen=True, slots=True)
class DownloadedNorm:
    reference: NormReference
    source_url: str
    retrieved_at: datetime
    content: bytes
    text: str
    last_amendment: Amendment | None

    def __post_init__(self) -> None:
        if self.retrieved_at.tzinfo is None:
            msg = "retrieved_at debe tener zona horaria"
            raise ValueError(msg)

    @property
    def text_sha256(self) -> str:
        """Huella del texto de la norma, no del HTML: el HTML trae partes que cambian en cada
        pedido (scripts del sitio), y la huella tiene que cambiar solo si cambia la norma."""
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()
