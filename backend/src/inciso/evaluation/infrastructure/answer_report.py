"""Salida de la evaluación de punta a punta: tablas en Markdown y detalle en JSON."""

from collections import Counter
from collections.abc import Sequence
from statistics import fmean

from inciso.answering.application.answer_question import Answer, NotFoundReason
from inciso.evaluation.application.evaluate_answers import AnswerResult, Verdict
from inciso.evaluation.domain.question import QuestionKind


def answers_table(results: Sequence[AnswerResult]) -> str:
    """Por tipo de pregunta. Cita la esperada: entre las que tienen disposición esperada.
    Responde de más: entre las que no la tienen, cuántas obtuvieron una respuesta."""
    lines = [
        "| Tipo | Preguntas | Correctas | Responde | Cita la esperada | Responde de más"
        " | Segundos por pregunta |",
        "|---|---|---|---|---|---|---|",
    ]
    for kind, group in _by_kind(results):
        with_expected = [r for r in group if r.question.expected]
        without = [r for r in group if not r.question.expected]
        cells = [
            str(kind),
            str(len(group)),
            _share([r.verdict is Verdict.CORRECT for r in group]),
            _share([r.answered for r in group]),
            _share([r.cites_expected for r in with_expected]),
            _share([r.answered for r in without]),
            f"{fmean(r.seconds for r in group):.1f}",
        ]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def reasons_table(results: Sequence[AnswerResult]) -> str:
    """Por qué terminó en "no encontré" cada pregunta que no se respondió."""
    lines = [
        "| Tipo | " + " | ".join(reason.value for reason in NotFoundReason) + " |",
        "|---|" + "---|" * len(NotFoundReason),
    ]
    for kind, group in _by_kind(results):
        counts = Counter(r.result.reason for r in group if not isinstance(r.result, Answer))
        cells = [str(kind), *(str(counts[reason]) for reason in NotFoundReason)]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _by_kind(
    results: Sequence[AnswerResult],
) -> list[tuple[QuestionKind, list[AnswerResult]]]:
    groups = [(kind, [r for r in results if r.question.kind is kind]) for kind in QuestionKind]
    return [(kind, group) for kind, group in groups if group]


def _share(values: Sequence[bool]) -> str:
    return f"{fmean(values):.0%}" if values else ""


def answer_details(results: Sequence[AnswerResult]) -> list[dict[str, object]]:
    details: list[dict[str, object]] = []
    for r in results:
        item: dict[str, object] = {
            "id": r.question.id,
            "kind": r.question.kind,
            "question": r.question.text,
            "verdict": r.verdict,
            "seconds": round(r.seconds, 1),
        }
        if isinstance(r.result, Answer):
            item["answer"] = r.result.text
            item["sources"] = [
                {"norm": s.norm, "provision": s.provision, "annex": s.annex, "quote": s.quote}
                for s in r.result.sources
            ]
        else:
            item["reason"] = r.result.reason
        details.append(item)
    return details
