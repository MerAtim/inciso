"""Lee la lista de normas del corpus (corpus.toml) y la valida."""

import tomllib
from importlib.resources import files
from typing import Any

from inciso.normativa.domain.norm import NormReference

_FIELDS = {"short_name": str, "number": int, "year": int, "portal_id": int, "topic": str}


def parse_manifest(text: str) -> list[NormReference]:
    data: dict[str, Any] = tomllib.loads(text)
    entries = data.get("norms")
    if not isinstance(entries, list) or not entries:
        msg = "corpus.toml no tiene normas ([[norms]])"
        raise ValueError(msg)
    references: list[NormReference] = []
    for position, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict) or set(entry) != set(_FIELDS):
            msg = f"corpus.toml, norma {position}: los campos deben ser {sorted(_FIELDS)}"
            raise ValueError(msg)
        for field, kind in _FIELDS.items():
            # bool es subclase de int: se rechaza explícitamente.
            if not isinstance(entry[field], kind) or isinstance(entry[field], bool):
                msg = f"corpus.toml, norma {position}: {field} debe ser {kind.__name__}"
                raise ValueError(msg)
        references.append(NormReference(**entry))
    return references


def load_manifest() -> list[NormReference]:
    text = files("inciso.normativa").joinpath("corpus.toml").read_text(encoding="utf-8")
    return parse_manifest(text)
