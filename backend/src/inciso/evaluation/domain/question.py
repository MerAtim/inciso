"""Preguntas del set de evaluación y las disposiciones que las responden."""

from dataclasses import dataclass
from enum import StrEnum

from inciso.normativa.domain.fragment import Fragment


class QuestionKind(StrEnum):
    DIRECT = "directa"
    PARAPHRASED = "parafraseada"
    UNANSWERABLE = "sin_respuesta"


@dataclass(frozen=True, slots=True)
class ProvisionKey:
    """Identifica un artículo o una sección de anexo, sin importar en cuántos fragmentos
    quedó dividido."""

    norm: str
    provision: str
    annex: str | None = None

    @classmethod
    def of(cls, fragment: Fragment) -> ProvisionKey:
        return cls(fragment.norm.short_name, fragment.provision, fragment.annex)


@dataclass(frozen=True, slots=True)
class Question:
    id: str
    kind: QuestionKind
    text: str
    expected: tuple[ProvisionKey, ...]

    def __post_init__(self) -> None:
        # Una pregunta sin respuesta no espera nada; las demás, al menos una disposición.
        if (self.kind is QuestionKind.UNANSWERABLE) != (not self.expected):
            msg = f"{self.id}: solo las preguntas sin respuesta van sin disposiciones esperadas"
            raise ValueError(msg)
