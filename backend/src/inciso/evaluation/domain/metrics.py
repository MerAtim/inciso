"""Métricas de la recuperación: si la disposición correcta aparece entre los primeros."""

from collections.abc import Sequence
from dataclasses import dataclass
from statistics import fmean

from inciso.evaluation.domain.question import ProvisionKey, Question, QuestionKind


@dataclass(frozen=True, slots=True)
class QuestionResult:
    """Las disposiciones más parecidas a una pregunta, de mayor a menor parecido."""

    question: Question
    ranking: tuple[ProvisionKey, ...]
    top_score: float

    @property
    def first_hit(self) -> int | None:
        """Puesto (desde 1) de la primera disposición esperada, o None si no aparece."""
        expected = set(self.question.expected)
        return next(
            (rank for rank, key in enumerate(self.ranking, start=1) if key in expected), None
        )

    def hit_at(self, k: int) -> bool:
        rank = self.first_hit
        return rank is not None and rank <= k


@dataclass(frozen=True, slots=True)
class KindSummary:
    """Resumen de un tipo de pregunta.

    hit_at_1 y hit_at_k: proporción de preguntas con la respuesta en el primer puesto y entre
    los primeros k. mrr: promedio de 1/puesto (0 si no aparece), premia que salga más arriba.
    top_score: parecido promedio del primer resultado; en las preguntas sin respuesta debería
    ser más bajo, y esa diferencia es la que permite decir "no encontré".
    """

    kind: QuestionKind
    questions: int
    hit_at_1: float | None
    hit_at_k: float | None
    mrr: float | None
    top_score: float


def summarize(results: Sequence[QuestionResult], *, k: int) -> list[KindSummary]:
    summaries = []
    for kind in QuestionKind:
        group = [result for result in results if result.question.kind is kind]
        if not group:
            continue
        answerable = kind is not QuestionKind.UNANSWERABLE
        summaries.append(
            KindSummary(
                kind=kind,
                questions=len(group),
                hit_at_1=fmean(r.hit_at(1) for r in group) if answerable else None,
                hit_at_k=fmean(r.hit_at(k) for r in group) if answerable else None,
                mrr=fmean(_reciprocal_rank(r) for r in group) if answerable else None,
                top_score=fmean(r.top_score for r in group),
            )
        )
    return summaries


def _reciprocal_rank(result: QuestionResult) -> float:
    rank = result.first_hit
    return 0.0 if rank is None else 1 / rank


@dataclass(frozen=True, slots=True)
class Minimum:
    """Lo mínimo que tiene que lograr la búsqueda sobre las preguntas con respuesta."""

    hit_at_k: float
    mrr: float


def shortfalls(results: Sequence[QuestionResult], minimum: Minimum, *, k: int) -> list[str]:
    """Qué métricas quedaron debajo del mínimo, explicadas; vacía si cumple."""
    answerable = [r for r in results if r.question.kind is not QuestionKind.UNANSWERABLE]
    if not answerable:
        return ["No hay preguntas con respuesta para medir"]
    hit_at_k = fmean(r.hit_at(k) for r in answerable)
    mrr = fmean(_reciprocal_rank(r) for r in answerable)
    problems = []
    if hit_at_k < minimum.hit_at_k:
        problems.append(
            f"Acierto @{k} de {hit_at_k:.0%}, debajo del mínimo de {minimum.hit_at_k:.0%}"
        )
    if mrr < minimum.mrr:
        problems.append(f"MRR de {mrr:.2f}, debajo del mínimo de {minimum.mrr:.2f}")
    return problems
