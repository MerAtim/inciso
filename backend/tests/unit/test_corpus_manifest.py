import pytest

from inciso.normativa.infrastructure.corpus_manifest import load_manifest, parse_manifest

VALID = """
[[norms]]
short_name = "RG 4291/2018"
number = 4291
year = 2018
portal_id = 313088
topic = "Factura electrónica"
"""


def test_project_manifest_is_valid_and_has_the_initial_corpus() -> None:
    names = [reference.short_name for reference in load_manifest()]

    assert names == ["RG 4291/2018", "RG 4290/2018", "RG 1415/2003", "RG 4367/2018"]


def test_parses_a_valid_entry() -> None:
    (reference,) = parse_manifest(VALID)

    assert reference.portal_id == 313088


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "no tiene normas"),
        ("norms = []", "no tiene normas"),
        (VALID.replace('topic = "Factura electrónica"', ""), "los campos"),
        (VALID + 'extra = "x"', "los campos"),
        (VALID.replace("number = 4291", 'number = "4291"'), "number debe ser int"),
        (VALID.replace("number = 4291", "number = true"), "number debe ser int"),
    ],
    ids=["vacio", "lista-vacia", "falta-campo", "campo-extra", "texto", "booleano"],
)
def test_rejects_invalid_manifests(text: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_manifest(text)
