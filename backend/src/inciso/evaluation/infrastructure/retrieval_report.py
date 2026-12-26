"""Salida de las mediciones: tabla en Markdown para el ADR y detalle por pregunta en JSON."""

from collections.abc import Sequence
from dataclasses import asdict

from inciso.evaluation.domain.metrics import KindSummary, QuestionResult, summarize

type NamedResults = tuple[str, Sequence[QuestionResult]]


def metrics_table(runs: Sequence[NamedResults], *, k: int, label: str) -> str:
    """Una fila por variante medida (modelo o modo de búsqueda) y tipo de pregunta."""
    lines = [
        f"| {label} | Tipo | Preguntas | Acierto @1 | Acierto @{k} | MRR | Parecido del 1.° |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, results in runs:
        lines.extend(_row(name, summary) for summary in summarize(results, k=k))
    return "\n".join(lines)


def _row(name: str, summary: KindSummary) -> str:
    def share(value: float | None) -> str:
        return "" if value is None else f"{value:.0%}"

    mrr = "" if summary.mrr is None else f"{summary.mrr:.2f}"
    return (
        f"| {name} | {summary.kind} | {summary.questions} | {share(summary.hit_at_1)}"
        f" | {share(summary.hit_at_k)} | {mrr} | {summary.top_score:.3f} |"
    )


def question_details(results: Sequence[QuestionResult], *, k: int) -> list[dict[str, object]]:
    """Cada pregunta con el puesto de su respuesta, el parecido del primer resultado y los
    primeros k encontrados: sirve para ver dónde falla cada variante."""
    return [
        {
            "id": result.question.id,
            "kind": result.question.kind,
            "question": result.question.text,
            "first_hit": result.first_hit,
            "top_score": round(result.top_score, 4),
            "expected": [asdict(key) for key in result.question.expected],
            "found": [asdict(key) for key in result.ranking[:k]],
        }
        for result in results
    ]
