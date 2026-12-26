"""Datos conocidos de las normas reales del corpus, sobre la descarga local.

Los textos no se versionan (ADR-0006), así que este test corre solo después de
`uv run python -m inciso.download_corpus`. La CI no lo corre.
"""

import re
from pathlib import Path

import pytest

from inciso.evaluation.infrastructure.question_file import load_questions
from inciso.normativa.domain.fragment import DEFAULT_MAX_CHARS, Provision, build_fragments
from inciso.normativa.infrastructure.corpus_manifest import load_manifest
from inciso.normativa.infrastructure.infoleg_parser import parse_provisions
from tests.evaluation_fakes import EVALUATION_SET

CORPUS = Path(__file__).resolve().parents[3] / "data" / "corpus"
REFERENCES = {reference.number: reference for reference in load_manifest()}

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not CORPUS.is_dir(), reason="sin corpus descargado en data/corpus"),
]


def _provisions(number: int) -> list[Provision]:
    page = (CORPUS / f"{REFERENCES[number].portal_id}.html").read_text(encoding="utf-8")
    return parse_provisions(page)


def _article_numbers(provisions: list[Provision]) -> set[int]:
    return {
        int(match.group())
        for provision in provisions
        if provision.annex is None and (match := re.search(r"\d+", provision.label))
    }


def test_rg_4291_has_its_45_articles_and_two_annexes() -> None:
    provisions = _provisions(4291)

    assert _article_numbers(provisions) == set(range(1, 46))
    assert {provision.annex for provision in provisions if provision.annex} == {
        "Anexo I",
        "Anexo II",
    }


def test_rg_4290_lacks_the_articles_repealed_by_rg_5893() -> None:
    assert _article_numbers(_provisions(4290)) == set(range(1, 31)) - {12, 13}


def test_rg_1415_lacks_title_iii_and_annex_vi_repealed_by_rg_4597() -> None:
    provisions = _provisions(1415)

    assert _article_numbers(provisions) == set(range(1, 69)) - set(range(36, 47))
    assert "Anexo VI" not in {provision.annex for provision in provisions}


def test_rg_1415_chapters_with_letters_are_headings() -> None:
    provisions = _provisions(1415)
    articles = {p.label: p for p in provisions if p.annex is None}

    assert not [p.label for p in provisions if "\nCAPITULO" in f"\n{p.text}"]
    assert articles["Artículo 7°"].headings[-1].startswith("CAPITULO D - ")
    assert not [h for p in provisions for h in p.headings if "Denominación" in h]


def test_rg_4291_article_8_lists_its_incisos() -> None:
    article = next(p for p in _provisions(4291) if p.label == "Artículo 8°")

    labels = [paragraph.label for paragraph in article.paragraphs if paragraph.label]
    assert labels[:2] == ["a)", "b)"]


def test_every_fragment_is_close_to_the_target_size() -> None:
    for number, reference in REFERENCES.items():
        fragments = build_fragments(reference, _provisions(number))
        assert fragments, reference.short_name
        assert max(len(fragment.text) for fragment in fragments) < 1.5 * DEFAULT_MAX_CHARS


def test_evaluation_set_cites_provisions_that_exist() -> None:
    numbers = {reference.short_name: reference.number for reference in REFERENCES.values()}
    provisions = {
        name: {(p.annex, p.label) for p in _provisions(number)} for name, number in numbers.items()
    }

    missing = [
        (question.id, key.provision)
        for question in load_questions(EVALUATION_SET)
        for key in question.expected
        if (key.annex, key.provision) not in provisions[key.norm]
    ]

    assert missing == []


def test_only_the_repealed_articles_are_not_in_force() -> None:
    repealed = {
        (number, p.label) for number in REFERENCES for p in _provisions(number) if not p.in_force
    }

    assert repealed == {
        (4291, "Artículo 27°"),
        (4291, "Artículo 30°"),
        *((1415, f"Artículo {n}°") for n in (7, 21, 22, 48, 49, 50, 55)),
    }
