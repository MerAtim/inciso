import pytest

from inciso.answering.application.citations import citation_is_verified
from inciso.answering.domain.model_answer import Citation
from inciso.normativa.application.search_normativa import StoredFragment
from tests.search_fakes import URL

FRAGMENTS = [
    StoredFragment(
        1,
        "RG 4291/2018",
        "Artículo 9°",
        None,
        ("CAPÍTULO B",),
        "Dentro de los CINCO (5) días.",
        URL,
    ),
    StoredFragment(2, "RG 4291/2018", "Artículo 10", None, (), "Usa <comillas> raras.", URL),
]


@pytest.mark.parametrize(
    ("citation", "expected"),
    [
        (Citation(1, "cinco (5) días"), True),
        (Citation(1, "capítulo b"), True),  # los títulos también se le mostraron
        (Citation(2, "cinco (5) días"), False),  # la frase es de otro fragmento
        (Citation(0, "cinco"), False),
        (Citation(3, "cinco"), False),
        (Citation(2, "usa \u2039comillas\u203a"), True),  # tal como se le mostró
    ],
)
def test_a_citation_needs_a_given_fragment_and_a_copied_quote(
    citation: Citation, expected: bool
) -> None:
    assert citation_is_verified(citation, FRAGMENTS) is expected
