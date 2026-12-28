"""Caso de uso: los fragmentos de la normativa que responden una pregunta, sin redactar nada.

Es lo que publica el servidor MCP (ADR-0014): el modelo del cliente redacta. Usa los mismos
límites y el mismo umbral de "no encontré" que AnswerQuestion (ADR-0012), para que un cliente
no reciba normas que no tienen que ver con la pregunta.
"""

import logging
import time
from collections.abc import Callable

from inciso.answering.application.answer_question import (
    DEFAULT_THRESHOLD,
    MAX_FRAGMENTS,
    QuestionError,
    Search,
    max_similarity,
    validate_question,
)
from inciso.normativa.application.search_normativa import StoredFragment

logger = logging.getLogger("inciso.answering")

FRAGMENTS_NOTICE = (
    "Fragmentos de la normativa vigente, tomados de argentina.gob.ar; el texto oficial es el "
    "del Boletín Oficial. Lo que se responda con ellos es orientativo y no reemplaza el "
    "consejo de un contador."
)


class FindFragments:
    def __init__(
        self,
        search: Search,
        *,
        threshold: float = DEFAULT_THRESHOLD,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self._search = search
        self._threshold = threshold
        self._clock = clock

    async def execute(self, question: str, count: int = MAX_FRAGMENTS) -> list[StoredFragment]:
        """Hasta `count` fragmentos, del más al menos relevante; ninguno si el más parecido no
        llega al umbral. Nunca más de MAX_FRAGMENTS: el umbral se midió con 5 (ADR-0014)."""
        question = validate_question(question)
        if not 1 <= count <= MAX_FRAGMENTS:
            msg = f"La cantidad de fragmentos tiene que ser de 1 a {MAX_FRAGMENTS}"
            raise QuestionError(msg)
        started = self._clock()
        hits = await self._search.execute(question, count)
        similarity = max_similarity(hits)
        found = similarity >= self._threshold
        fragments = [hit.fragment for hit in hits[:count]] if found else []
        # Sin el texto de la pregunta: puede traer datos personales (ADR-0010, LLM02).
        logger.info(
            "Búsqueda: resultado=%s caracteres=%d fragmentos=%d parecido=%.3f segundos=%.2f",
            "encontrada" if found else "no_encontre",
            len(question),
            len(fragments),
            similarity,
            self._clock() - started,
        )
        return fragments
