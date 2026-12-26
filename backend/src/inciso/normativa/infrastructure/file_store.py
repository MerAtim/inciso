"""Adaptador: guarda el corpus descargado en disco, con un índice que permite verificarlo."""

import asyncio
import json
from collections.abc import Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from inciso.normativa.application.download_corpus import NormSourceError
from inciso.normativa.domain.norm import Amendment, DownloadedNorm, NormReference
from inciso.normativa.infrastructure.infoleg_text import extract_text

INDEX_NAME = "corpus.lock.json"
SOURCE_NOTE = (
    "Texto actualizado de InfoLEG (argentina.gob.ar), licencia CC BY 4.0. "
    "Es informativo: el texto oficial es el publicado en el Boletín Oficial."
)


def _write_atomically(path: Path, content: bytes) -> None:
    # Se escribe a un temporal y se renombra: un corte a mitad nunca deja un archivo a medias.
    temporary = path.with_name(f"{path.name}.tmp")
    temporary.write_bytes(content)
    temporary.replace(path)


def build_index(norms: Sequence[DownloadedNorm], generated_at: datetime) -> dict[str, object]:
    return {
        "generated_at": generated_at.isoformat(timespec="seconds"),
        "source": SOURCE_NOTE,
        "norms": [
            {
                "short_name": norm.reference.short_name,
                "topic": norm.reference.topic,
                "portal_id": norm.reference.portal_id,
                "file": f"{norm.reference.portal_id}.html",
                "source_url": norm.source_url,
                "retrieved_at": norm.retrieved_at.isoformat(timespec="seconds"),
                "text_sha256": norm.text_sha256,
                "bytes": len(norm.content),
                "last_amendment": None
                if norm.last_amendment is None
                else {
                    "norm": norm.last_amendment.norm,
                    "published_on": norm.last_amendment.published_on.isoformat(),
                },
            }
            for norm in sorted(norms, key=lambda norm: norm.reference.portal_id)
        ],
    }


class FileSystemNormStore:
    def __init__(self, root: Path) -> None:
        self._root = root

    async def save(self, norms: Sequence[DownloadedNorm]) -> None:
        await asyncio.to_thread(self._save, norms)

    def _save(self, norms: Sequence[DownloadedNorm]) -> None:
        self._root.mkdir(parents=True, exist_ok=True)
        for norm in norms:
            _write_atomically(self._root / f"{norm.reference.portal_id}.html", norm.content)
        index = build_index(norms, datetime.now(UTC))
        text = json.dumps(index, ensure_ascii=False, indent=2) + "\n"
        # El índice va último: si existe y está completo, los archivos que nombra también.
        _write_atomically(self._root / INDEX_NAME, text.encode("utf-8"))


class FileSystemNormSource:
    """Fuente que lee el corpus ya descargado, sin tocar la red.

    Verifica cada archivo contra la huella del índice: si alguien lo editó o se cortó la
    copia, falla en vez de ingerir un texto distinto del que se descargó.
    """

    def __init__(self, root: Path) -> None:
        self._root = root
        self._index: dict[int, dict[str, Any]] | None = None

    async def fetch(self, reference: NormReference) -> DownloadedNorm:
        return await asyncio.to_thread(self._fetch, reference)

    def _load_index(self) -> dict[int, dict[str, Any]]:
        if self._index is None:
            path = self._root / INDEX_NAME
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                self._index = {int(entry["portal_id"]): entry for entry in data["norms"]}
            except (OSError, ValueError, KeyError, TypeError) as exc:
                msg = f"No se pudo leer el índice del corpus en {path}: {exc}"
                raise NormSourceError(msg) from exc
        return self._index

    def _fetch(self, reference: NormReference) -> DownloadedNorm:
        entry = self._load_index().get(reference.portal_id)
        if entry is None:
            msg = f"{reference.short_name}: no está en el corpus descargado; corré la descarga"
            raise NormSourceError(msg)
        try:
            content = (self._root / str(entry["file"])).read_bytes()
            text = extract_text(content.decode("utf-8"))
            amendment = entry["last_amendment"]
            norm = DownloadedNorm(
                reference=reference,
                source_url=str(entry["source_url"]),
                retrieved_at=datetime.fromisoformat(str(entry["retrieved_at"])),
                content=content,
                text=text,
                last_amendment=None
                if amendment is None
                else Amendment(
                    norm=str(amendment["norm"]),
                    published_on=date.fromisoformat(str(amendment["published_on"])),
                ),
            )
        except (OSError, ValueError, KeyError, TypeError) as exc:
            msg = f"{reference.short_name}: el corpus descargado está incompleto ({exc})"
            raise NormSourceError(msg) from exc
        if norm.text_sha256 != entry.get("text_sha256"):
            msg = f"{reference.short_name}: el archivo no coincide con la huella del índice"
            raise NormSourceError(msg)
        return norm
