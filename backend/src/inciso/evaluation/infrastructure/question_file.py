"""Lee el set de evaluación (evaluation/questions.toml) y lo valida."""

import tomllib
from collections import Counter
from pathlib import Path
from typing import Any

from inciso.evaluation.domain.question import ProvisionKey, Question, QuestionKind

_QUESTION_FIELDS = {"id", "kind", "question", "expected", "answer"}
_EXPECTED_FIELDS = {"norm", "provision"}


def parse_questions(text: str) -> list[Question]:
    data: dict[str, Any] = tomllib.loads(text)
    entries = data.get("questions")
    if not isinstance(entries, list) or not entries:
        msg = "El set de evaluación no tiene preguntas ([[questions]])"
        raise ValueError(msg)
    questions = [_question(entry, position) for position, entry in enumerate(entries, start=1)]
    repeated = sorted(id_ for id_, count in Counter(q.id for q in questions).items() if count > 1)
    if repeated:
        msg = f"El set de evaluación repite ids: {', '.join(repeated)}"
        raise ValueError(msg)
    return questions


def load_questions(path: Path) -> list[Question]:
    return parse_questions(path.read_text(encoding="utf-8"))


def _question(entry: object, position: int) -> Question:
    if not isinstance(entry, dict) or set(entry) != _QUESTION_FIELDS:
        msg = f"Pregunta {position}: los campos deben ser {sorted(_QUESTION_FIELDS)}"
        raise ValueError(msg)
    texts = [entry[field] for field in ("id", "question", "answer")]
    if not all(isinstance(text, str) and text.strip() for text in texts):
        msg = f"Pregunta {position}: id, question y answer deben ser textos no vacíos"
        raise ValueError(msg)
    try:
        kind = QuestionKind(entry["kind"])
    except ValueError:
        msg = f"{entry['id']}: tipo desconocido {entry['kind']!r}"
        raise ValueError(msg) from None
    if not isinstance(entry["expected"], list):
        msg = f"{entry['id']}: expected debe ser una lista"
        raise ValueError(msg)
    expected = tuple(_expected(item, entry["id"]) for item in entry["expected"])
    return Question(entry["id"], kind, entry["question"], expected)


def _expected(item: object, question_id: str) -> ProvisionKey:
    if (
        not isinstance(item, dict)
        or not _EXPECTED_FIELDS <= set(item) <= {*_EXPECTED_FIELDS, "annex"}
        or not all(isinstance(value, str) for value in item.values())
    ):
        msg = f"{question_id}: cada disposición esperada lleva norm, provision y opcional annex"
        raise ValueError(msg)
    return ProvisionKey(item["norm"], item["provision"], item.get("annex"))
