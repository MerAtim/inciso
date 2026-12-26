"""Caso de uso: medir qué tan bien encuentra un modelo de vectores las disposiciones del set.

La búsqueda se hace en memoria contra todos los fragmentos: así se mide el modelo, no la
base de datos. Con unos cientos de fragmentos, comparar contra todos es instantáneo.
"""

import math
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from inciso.evaluation.domain.metrics import QuestionResult
from inciso.evaluation.domain.question import ProvisionKey, Question
from inciso.normativa.application.embedding_model import EmbeddingModel
from inciso.normativa.domain.embedding import Embedding
from inciso.normativa.domain.fragment import Fragment

type DocumentText = Callable[[Fragment], str]
DEFAULT_DEPTH = 10


def text_only(fragment: Fragment) -> str:
    return fragment.text


def with_headings(fragment: Fragment) -> str:
    """Los títulos del capítulo delante del texto: suelen nombrar el tema que el artículo
    no repite, como "COMPROBANTES CLASE C"."""
    return "\n".join([*fragment.headings, fragment.text])


@dataclass(frozen=True, slots=True)
class RetrievalRun:
    model: str
    results: tuple[QuestionResult, ...]
    documents_seconds: float
    queries_seconds: float


class EvaluateRetrieval:
    def __init__(
        self,
        model: EmbeddingModel,
        *,
        document_text: DocumentText = with_headings,
        depth: int = DEFAULT_DEPTH,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self._model = model
        self._document_text = document_text
        self._depth = depth
        self._clock = clock

    async def execute(
        self, fragments: Sequence[Fragment], questions: Sequence[Question]
    ) -> RetrievalRun:
        start = self._clock()
        vectors = await self._model.embed_documents([self._document_text(f) for f in fragments])
        documents_seconds = self._clock() - start

        start = self._clock()
        queries = [await self._model.embed_query(question.text) for question in questions]
        queries_seconds = self._clock() - start

        keys = [ProvisionKey.of(fragment) for fragment in fragments]
        results = tuple(
            self._rank(question, query, keys, vectors)
            for question, query in zip(questions, queries, strict=True)
        )
        return RetrievalRun(self._model.name, results, documents_seconds, queries_seconds)

    def _rank(
        self,
        question: Question,
        query: Embedding,
        keys: Sequence[ProvisionKey],
        vectors: Sequence[Embedding],
    ) -> QuestionResult:
        # Un artículo dividido en varios fragmentos cuenta una vez, con su mejor parecido:
        # si no, un artículo largo ocuparía varios de los primeros puestos.
        best: dict[ProvisionKey, float] = {}
        for key, vector in zip(keys, vectors, strict=True):
            score = cosine(query, vector)
            if score > best.get(key, -math.inf):
                best[key] = score
        ranking = sorted(best, key=best.__getitem__, reverse=True)[: self._depth]
        top_score = best[ranking[0]] if ranking else 0.0
        return QuestionResult(question, tuple(ranking), top_score)


def cosine(a: Embedding, b: Embedding) -> float:
    """Parecido entre dos vectores, de -1 a 1, sin importar su largo."""
    if a.dimensions != b.dimensions:
        msg = f"No se comparan vectores de {a.dimensions} y {b.dimensions} dimensiones"
        raise ValueError(msg)
    norms = math.hypot(*a.values) * math.hypot(*b.values)
    return math.sumprod(a.values, b.values) / norms if norms else 0.0
