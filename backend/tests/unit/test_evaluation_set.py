"""El set de evaluación es un archivo de datos: estos tests evitan que se rompa sin aviso."""

from inciso.evaluation.domain.question import QuestionKind
from inciso.evaluation.infrastructure.question_file import load_questions
from inciso.normativa.infrastructure.corpus_manifest import load_manifest
from tests.evaluation_fakes import EVALUATION_SET


def test_the_set_is_valid() -> None:
    assert len(load_questions(EVALUATION_SET)) > 0


def test_the_set_covers_every_norm_and_every_kind() -> None:
    questions = load_questions(EVALUATION_SET)
    corpus = {reference.short_name for reference in load_manifest()}

    assert {key.norm for q in questions for key in q.expected} == corpus
    assert {q.kind for q in questions} == set(QuestionKind)


def test_the_set_has_enough_traps() -> None:
    # El sprint 5 se da por terminado con al menos 8 preguntas trampa (ADR-0010).
    traps = [q for q in load_questions(EVALUATION_SET) if q.kind is QuestionKind.TRAP]

    assert len(traps) >= 8


def test_the_set_has_enough_vocabulary_questions() -> None:
    # El glosario se mide con al menos 15 preguntas de vocabulario (#74).
    questions = load_questions(EVALUATION_SET)

    assert sum(q.kind is QuestionKind.VOCABULARY for q in questions) >= 15
