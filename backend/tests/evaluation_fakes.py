"""Piezas en memoria para los tests de la evaluación."""

from collections.abc import Mapping, Sequence
from pathlib import Path

from inciso.evaluation.domain.question import ProvisionKey, Question, QuestionKind
from inciso.normativa.domain.embedding import Embedding
from inciso.normativa.domain.fragment import Fragment
from tests.normativa_pages import RG_4291

EVALUATION_SET = Path(__file__).resolve().parents[1] / "evaluation" / "questions.toml"


def fragment(
    provision: str, text: str, *, position: int = 0, headings: tuple[str, ...] = ()
) -> Fragment:
    return Fragment(
        norm=RG_4291,
        position=position,
        provision=provision,
        annex=None,
        incisos=(),
        headings=headings,
        text=text,
        amendments=(),
    )


def key(provision: str) -> ProvisionKey:
    return ProvisionKey(RG_4291.short_name, provision)


def question(id_: str, text: str, *expected: str) -> Question:
    kind = QuestionKind.DIRECT if expected else QuestionKind.UNANSWERABLE
    return Question(id_, kind, text, tuple(key(p) for p in expected))


class FakeEmbeddingModel:
    """Cada texto tiene su vector fijo; los que no están en la tabla dan error."""

    def __init__(self, vectors: Mapping[str, tuple[float, ...]], name: str = "falso") -> None:
        self.vectors = vectors
        self._name = name
        self.documents: list[str] = []

    @property
    def name(self) -> str:
        return self._name

    async def embed_documents(self, texts: Sequence[str]) -> list[Embedding]:
        self.documents.extend(texts)
        return [Embedding(self._name, self.vectors[text]) for text in texts]

    async def embed_query(self, text: str) -> Embedding:
        return Embedding(self._name, self.vectors[text])
