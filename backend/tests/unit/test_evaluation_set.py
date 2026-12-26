"""El set de evaluación es un archivo de datos: estos tests evitan que se rompa sin aviso."""

from collections import Counter

from inciso.normativa.infrastructure.corpus_manifest import load_manifest
from tests.evaluation_set import questions

KINDS = {"directa", "parafraseada", "sin_respuesta"}


def test_ids_are_unique() -> None:
    repeated = [id_ for id_, count in Counter(q["id"] for q in questions()).items() if count > 1]

    assert repeated == []


def test_every_question_has_a_known_kind_and_an_answer() -> None:
    for question in questions():
        assert question["kind"] in KINDS, question["id"]
        assert question["question"].strip(), question["id"]
        assert question["answer"].strip(), question["id"]


def test_only_unanswerable_questions_lack_expected_provisions() -> None:
    for question in questions():
        unanswerable = question["kind"] == "sin_respuesta"
        assert (question["expected"] == []) == unanswerable, question["id"]


def test_expected_norms_belong_to_the_corpus() -> None:
    corpus = {reference.short_name for reference in load_manifest()}

    cited = {e["norm"] for q in questions() for e in q["expected"]}

    assert cited <= corpus


def test_the_set_covers_every_norm_and_every_kind() -> None:
    corpus = {reference.short_name for reference in load_manifest()}

    assert {e["norm"] for q in questions() for e in q["expected"]} == corpus
    assert {q["kind"] for q in questions()} == KINDS
