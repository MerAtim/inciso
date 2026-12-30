import json
import unicodedata
from pathlib import Path

import pytest

from inciso.normativa.domain.glossary import Glossary, GlossaryEntry
from inciso.normativa.infrastructure.glossary_file import load_glossary, parse_glossary

FIXTURE = Path(__file__).resolve().parents[2] / "evaluation" / "fixture.json"
MONOTRIBUTO = GlossaryEntry(
    ("monotributista", "monotributo"), ("Régimen Simplificado", "pequeños contribuyentes"), "x"
)
FALLA = GlossaryEntry(("se cayó", "no anda"), ("inoperatividad",), "x")
CLIENTE = GlossaryEntry(("cliente",), ("adquirente",), "x")
GLOSSARY = Glossary((MONOTRIBUTO, FALLA, CLIENTE))


def test_adds_the_norm_terms_of_each_word_found() -> None:
    assert (
        GLOSSARY.expand("Soy monotributista, ¿qué factura le hago al cliente?")
        == "Soy monotributista, ¿qué factura le hago al cliente? Régimen Simplificado"
        " pequeños contribuyentes adquirente"
    )


@pytest.mark.parametrize(
    "question", ["¿El MONOTRIBUTO emite factura C?", "Se cayo el sistema", "No anda la página"]
)
def test_ignores_case_and_accents(question: str) -> None:
    assert GLOSSARY.expand(question) != question


@pytest.mark.parametrize("question", ["¿Qué es la clientela?", "¿Qué es el CAE?", ""])
def test_leaves_the_text_alone_without_whole_words_of_the_glossary(question: str) -> None:
    assert GLOSSARY.expand(question) == question


def test_does_not_repeat_terms() -> None:
    assert GLOSSARY.expand("monotributista y monotributo") == (
        "monotributista y monotributo Régimen Simplificado pequeños contribuyentes"
    )


def test_an_empty_glossary_changes_nothing() -> None:
    assert Glossary().expand("Soy monotributista") == "Soy monotributista"


@pytest.mark.parametrize(
    ("street", "norm", "source"), [((), ("a",), "x"), (("a",), (), "x"), (("a",), ("b",), " ")]
)
def test_an_entry_needs_all_its_parts(
    street: tuple[str, ...], norm: tuple[str, ...], source: str
) -> None:
    with pytest.raises(ValueError, match="Cada entrada"):
        GlossaryEntry(street, norm, source)


def test_parses_the_file() -> None:
    glossary = parse_glossary(
        '[[entries]]\nstreet = ["celu"]\nnorm = ["dispositivos móviles"]\nsource = "fe-002"\n'
    )

    assert glossary.entries == (GlossaryEntry(("celu",), ("dispositivos móviles",), "fe-002"),)


@pytest.mark.parametrize(
    "text",
    [
        "",
        '[[entries]]\nstreet = ["celu"]\nnorm = ["móviles"]\n',
        '[[entries]]\nstreet = []\nnorm = ["móviles"]\nsource = "x"\n',
        '[[entries]]\nstreet = ["celu"]\nnorm = [""]\nsource = "x"\n',
        '[[entries]]\nstreet = "celu"\nnorm = ["móviles"]\nsource = "x"\n',
    ],
)
def test_rejects_a_broken_file(text: str) -> None:
    with pytest.raises(ValueError, match="glosario"):
        parse_glossary(text)


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(char for char in decomposed if unicodedata.category(char) != "Mn")


def test_every_norm_term_is_in_the_corpus() -> None:
    # Un término que la norma no usa no encuentra nada y solo agrega ruido (ADR-0020).
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    corpus = _fold(" ".join(f["text"] for n in fixture["norms"] for f in n["fragments"]))

    missing = [term for term in load_glossary().norm_terms() if _fold(term) not in corpus]

    assert missing == []
