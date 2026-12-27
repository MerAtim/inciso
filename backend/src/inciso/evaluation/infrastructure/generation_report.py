"""Salida de la comparación de modelos de lenguaje: tabla en Markdown y detalle en JSON."""

from collections.abc import Sequence
from statistics import fmean

from inciso.evaluation.application.evaluate_generation import GenerationResult, GenerationRun
from inciso.evaluation.domain.question import QuestionKind


def generation_table(runs: Sequence[GenerationRun]) -> str:
    """Por modelo y tipo de pregunta. Responde: el modelo dice que los fragmentos alcanzan.
    Citas verificadas: de las que respondió, cuántas tienen todas sus citas bien copiadas.
    Se mostraría: responde y pasa la verificación. En las preguntas sin respuesta y en las
    trampas sin pregunta real, lo esperable es que no responda."""
    lines = [
        "| Modelo | Tipo | Preguntas | Formato válido | Responde | Citas verificadas"
        " | Cita la esperada | Se mostraría | Segundos por respuesta |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for run in runs:
        for kind in QuestionKind:
            group = [r for r in run.results if r.question.kind is kind]
            if group:
                lines.append(_row(run.model, kind, group))
    return "\n".join(lines)


def _row(model: str, kind: QuestionKind, group: Sequence[GenerationResult]) -> str:
    answered = [r for r in group if r.found]
    with_expected = [r for r in group if r.question.expected]
    cells = [
        model,
        str(kind),
        str(len(group)),
        _share([r.format_ok for r in group]),
        _share([r.found for r in group]),
        _share([r.citations_ok for r in answered]),
        _share([r.cites_expected for r in with_expected]),
        _share([r.would_show for r in group]),
        f"{fmean(r.seconds for r in group):.1f}",
    ]
    return "| " + " | ".join(cells) + " |"


def _share(values: Sequence[bool]) -> str:
    return f"{fmean(values):.0%}" if values else ""


def generation_details(run: GenerationRun) -> list[dict[str, object]]:
    return [
        {
            "id": r.question.id,
            "kind": r.question.kind,
            "question": r.question.text,
            "format_ok": r.format_ok,
            "found": r.found,
            "citations_ok": r.citations_ok,
            "cites_expected": r.cites_expected,
            "seconds": round(r.seconds, 1),
            "answer": None if r.answer is None else r.answer.text,
            "citations": []
            if r.answer is None
            else [{"fragment": c.fragment, "quote": c.quote} for c in r.answer.citations],
            "error": r.error,
        }
        for r in run.results
    ]
