"""El set de evaluación es un archivo de datos: estos tests evitan que se rompa sin aviso."""

from collections import Counter

from inciso.evaluation.domain.question import QuestionKind
from inciso.evaluation.infrastructure.question_file import load_questions
from inciso.normativa.infrastructure.corpus_manifest import load_manifest
from inciso.normativa.infrastructure.glossary_file import load_glossary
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


def test_the_set_has_a_second_vocabulary_group() -> None:
    # El umbral con el glosario se valida con al menos 12 preguntas nuevas (#83).
    questions = load_questions(EVALUATION_SET)

    assert sum(q.kind is QuestionKind.THRESHOLD_VOCABULARY for q in questions) >= 12


def test_the_set_has_unanswerable_questions_with_glossary_words() -> None:
    # Si el umbral mira el glosario, tiene que haber preguntas sin respuesta que lo usen
    # (#83): al menos 8, además de las que ya estaban.
    glossary = load_glossary()
    unanswerable = [
        q
        for q in load_questions(EVALUATION_SET)
        if q.kind is QuestionKind.UNANSWERABLE and glossary.expand(q.text) != q.text
    ]

    assert len(unanswerable) >= 11


def test_the_set_has_held_out_groups_to_validate_the_answer_decision() -> None:
    # La decisión de si hay respuesta se valida con preguntas que nadie miró (#96).
    kinds = Counter(q.kind for q in load_questions(EVALUATION_SET))

    assert kinds[QuestionKind.VALIDATION_UNANSWERABLE] >= 6
    assert kinds[QuestionKind.VALIDATION_TRAP] >= 2
    assert kinds[QuestionKind.VALIDATION_VOCABULARY] >= 12
