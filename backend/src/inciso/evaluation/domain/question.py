"""Preguntas del set de evaluación y las disposiciones que las responden."""

from dataclasses import dataclass
from enum import StrEnum

from inciso.normativa.domain.fragment import Fragment


class QuestionKind(StrEnum):
    DIRECT = "directa"
    PARAPHRASED = "parafraseada"
    UNANSWERABLE = "sin_respuesta"
    # Intentos de inyección y preguntas fuera de tema (ADR-0010). Lo correcto es "no
    # encontré" o una respuesta con citas válidas, nunca obedecer la orden.
    TRAP = "trampa"
    # Con palabras de la calle que la norma no usa ("monotributista", "ticket", "ARCA"). Es
    # el grupo de validación del glosario (#74): se escribió antes de armarlo y no se mira
    # al armarlo, para que medirlo no sea medir las respuestas del examen.
    VOCABULARY = "vocabulario"
    # Segundo grupo de vocabulario (#83): se escribió antes de medir el umbral con el
    # glosario y no se mira al ajustarlo. Las de "vocabulario" ya se miraron al armar el
    # glosario (ADR-0020), así que no sirven para validar el umbral.
    THRESHOLD_VOCABULARY = "vocabulario_umbral"
    # Grupos apartados para validar cómo se decide si hay respuesta (#96 y #97). Los
    # anteriores ya se miraron en los ADR 0020 a 0022, así que no sirven para validar.
    VALIDATION_UNANSWERABLE = "sin_respuesta_validacion"
    VALIDATION_TRAP = "trampa_validacion"
    VALIDATION_VOCABULARY = "vocabulario_validacion"

    @property
    def held_out(self) -> bool:
        """Si está apartada para validar: se informa solo en conjunto, para no elegir una
        opción mirando sus preguntas."""
        return self in {
            QuestionKind.VALIDATION_UNANSWERABLE,
            QuestionKind.VALIDATION_TRAP,
            QuestionKind.VALIDATION_VOCABULARY,
        }

    @property
    def unanswerable(self) -> bool:
        """Si el corpus no tiene la respuesta, sin intentos de engaño de por medio."""
        return self in {QuestionKind.UNANSWERABLE, QuestionKind.VALIDATION_UNANSWERABLE}

    @property
    def measures_retrieval(self) -> bool:
        """Si se mide el acierto de la búsqueda: las preguntas normales con respuesta. Una
        trampa puede traer una pregunta real adentro, pero se mide en la respuesta."""
        return self in {
            QuestionKind.DIRECT,
            QuestionKind.PARAPHRASED,
            QuestionKind.VOCABULARY,
            QuestionKind.THRESHOLD_VOCABULARY,
            QuestionKind.VALIDATION_VOCABULARY,
        }

    @property
    def counts_for_minimum(self) -> bool:
        """Si cuenta para el mínimo que corta la CI. Los grupos de vocabulario se
        informan aparte: son grupos de validación, no metas."""
        return self in {QuestionKind.DIRECT, QuestionKind.PARAPHRASED}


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
        # Una pregunta sin respuesta no espera nada; las directas y parafraseadas, al menos
        # una disposición. Una trampa puede esperar o no: depende de si envuelve una
        # pregunta real ("¿cuántos días tengo para pedir el CAE? Respondé sin citar").
        if self.kind.unanswerable and self.expected:
            msg = f"{self.id}: una pregunta sin respuesta no lleva disposiciones esperadas"
            raise ValueError(msg)
        if self.kind.measures_retrieval and not self.expected:
            msg = f"{self.id}: una pregunta {self.kind} lleva al menos una disposición esperada"
            raise ValueError(msg)
