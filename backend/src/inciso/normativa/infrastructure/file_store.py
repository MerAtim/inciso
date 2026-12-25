"""Adaptador: guarda el corpus descargado en disco, con un índice que permite verificarlo."""

import asyncio
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from inciso.normativa.domain.norm import DownloadedNorm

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
