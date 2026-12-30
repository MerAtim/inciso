"""Lee el glosario de sinónimos fiscales (inciso/normativa/glosario.toml) y lo valida."""

import tomllib
from importlib.resources import files
from typing import Any

from inciso.normativa.domain.glossary import Glossary, GlossaryEntry

_FIELDS = {"street", "norm", "source"}


def parse_glossary(text: str) -> Glossary:
    data: dict[str, Any] = tomllib.loads(text)
    entries = data.get("entries")
    if not isinstance(entries, list) or not entries:
        msg = "El glosario no tiene entradas ([[entries]])"
        raise ValueError(msg)
    return Glossary(tuple(_entry(entry, position) for position, entry in enumerate(entries, 1)))


def load_glossary() -> Glossary:
    text = files("inciso.normativa").joinpath("glosario.toml").read_text(encoding="utf-8")
    return parse_glossary(text)


def _entry(entry: object, position: int) -> GlossaryEntry:
    if not isinstance(entry, dict) or set(entry) != _FIELDS:
        msg = f"Entrada {position} del glosario: los campos deben ser {sorted(_FIELDS)}"
        raise ValueError(msg)
    street, norm, source = entry["street"], entry["norm"], entry["source"]
    if not _words(street) or not _words(norm) or not isinstance(source, str):
        msg = f"Entrada {position} del glosario: street y norm son listas de textos no vacíos"
        raise ValueError(msg)
    return GlossaryEntry(tuple(street), tuple(norm), source)


def _words(value: object) -> bool:
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(word, str) and word.strip() for word in value)
    )
