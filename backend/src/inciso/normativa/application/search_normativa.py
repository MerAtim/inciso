"""Caso de uso: buscar en la normativa vigente los fragmentos que responden una pregunta."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from inciso.normativa.application.embedding_model import EmbeddingModel
from inciso.normativa.domain.embedding import Embedding
from inciso.normativa.domain.glossary import Glossary
from inciso.normativa.domain.query import search_text
from inciso.normativa.domain.ranking import DEFAULT_RRF_K, reciprocal_rank_fusion

# Cuántos candidatos trae cada búsqueda antes de fusionar. Con más, la fusión puede rescatar
# un fragmento que una búsqueda dejó lejos; con unos cientos de fragmentos, 50 alcanza.
DEFAULT_CANDIDATES = 50


class SearchMode(StrEnum):
    HYBRID = "hibrida"
    SEMANTIC = "vectores"
    LEXICAL = "texto"


@dataclass(frozen=True, slots=True)
class StoredFragment:
    id: int
    norm: str
    provision: str
    annex: str | None
    headings: tuple[str, ...]
    text: str
    # La norma completa en argentina.gob.ar: el enlace que se muestra sale de acá (ADR-0010).
    source_url: str


@dataclass(frozen=True, slots=True)
class SearchHit:
    """score ordena los resultados y su escala depende del modo. similarity es el parecido
    de vectores (de -1 a 1) cuando el fragmento salió en esa búsqueda: es comparable entre
    preguntas, así que sirve para decidir si no se encontró nada."""

    fragment: StoredFragment
    score: float
    similarity: float | None


class FragmentIndex(Protocol):
    """Puerto: las dos búsquedas sobre los fragmentos vigentes. Cada una devuelve ids, del
    más parecido al menos parecido."""

    async def semantic(self, query: Embedding, limit: int) -> list[tuple[int, float]]:
        """Por parecido de vectores con los del mismo modelo que la consulta: cada id con
        su parecido."""
        ...

    async def lexical(self, text: str, limit: int) -> list[int]:
        """Por las palabras de la consulta, sin importar sus terminaciones."""
        ...

    async def fetch(self, ids: Sequence[int]) -> list[StoredFragment]: ...


class SearchNormativa:
    def __init__(
        self,
        model: EmbeddingModel,
        index: FragmentIndex,
        *,
        mode: SearchMode = SearchMode.HYBRID,
        candidates: int = DEFAULT_CANDIDATES,
        glossary: Glossary | None = None,
    ) -> None:
        if candidates < 1:
            msg = "La cantidad de candidatos tiene que ser al menos 1"
            raise ValueError(msg)
        self._model = model
        self._index = index
        self._mode = mode
        self._candidates = candidates
        self._glossary = glossary or Glossary()

    async def execute(self, question: str, limit: int) -> list[SearchHit]:
        """Los fragmentos más relevantes, del más al menos relevante. Busca con la pregunta
        sin saludos ni datos de quien pregunta (ADR-0019), y por palabras le suma los
        términos de la norma del glosario (ADR-0020); el vector no los lleva."""
        text = search_text(question)
        rankings: list[list[int]] = []
        similarity: dict[int, float] = {}
        if self._mode is not SearchMode.LEXICAL:
            query = await self._model.embed_query(text)
            similarity = dict(await self._index.semantic(query, self._candidates))
            rankings.append(list(similarity))
        if self._mode is not SearchMode.SEMANTIC:
            rankings.append(
                await self._index.lexical(self._glossary.expand(text), self._candidates)
            )
        fused = reciprocal_rank_fusion(rankings, k=DEFAULT_RRF_K)[:limit]
        found = {f.id: f for f in await self._index.fetch([i for i, _ in fused])}
        return [SearchHit(found[i], score, similarity.get(i)) for i, score in fused if i in found]
