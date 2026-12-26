from dataclasses import replace
from datetime import date

import pytest

from inciso.normativa.domain.fragment import (
    Fragment,
    Paragraph,
    Provision,
    build_fragments,
    fragments_sha256,
    split_provision,
)
from inciso.normativa.domain.norm import Amendment
from tests.normativa_pages import RG_4291


def _p(text: str, label: str | None = None) -> Paragraph:
    return Paragraph(text=f"{label} {text}" if label else text, label=label)


def _provision(*paragraphs: Paragraph, label: str = "Artículo 8°") -> Provision:
    return Provision(label=label, headings=("TÍTULO I",), paragraphs=paragraphs)


def test_short_provision_is_a_single_fragment() -> None:
    provision = _provision(_p("ARTÍCULO 8°.- Pautas:"), _p("uno", "a)"), _p("dos", "b)"))

    assert split_provision(provision, max_chars=500) == [((), provision.text)]


def test_long_provision_is_split_between_incisos_repeating_the_lead() -> None:
    lead = _p("ARTÍCULO 8°.- Se deberán observar las pautas:")
    provision = _provision(lead, _p("x" * 60, "a)"), _p("y" * 60, "b)"), _p("z" * 60, "c)"))

    parts = split_provision(provision, max_chars=150)

    assert [labels for labels, _ in parts] == [("a)",), ("b)",), ("c)",)]
    assert all(text.startswith(lead.text) for _, text in parts)


def test_nested_points_stay_with_their_inciso() -> None:
    provision = _provision(
        _p("ARTÍCULO 14.- Casos:"),
        _p("primero", "a)"),
        _p("detalle " * 8, "1."),
        _p("detalle " * 8, "2."),
        _p("segundo " * 8, "b)"),
    )

    parts = split_provision(provision, max_chars=170)

    assert [labels for labels, _ in parts] == [("a)",), ("b)",)]
    assert "2. detalle" in parts[0][1]


def test_nested_list_of_the_same_kind_is_not_taken_as_top_level() -> None:
    """Caso real del artículo 20 de la RG 4290: puntos 1 a 6 dentro del punto 1."""
    provision = _provision(
        _p("ARTÍCULO 20.- Modifícase:"),
        _p("Sustitúyese el Artículo 17 " + "x" * 40, "1."),
        _p("Punto de venta.", "1."),
        _p("Código de comprobante.", "2."),
        _p("Cantidad solicitada.", "3."),
        _p("Sustitúyese el punto 1. " + "y" * 80, "2."),
        _p("Déjase sin efecto el inciso j). " + "z" * 80, "3."),
    )

    parts = split_provision(provision, max_chars=200)

    assert [labels for labels, _ in parts] == [("1.",), ("2.",), ("3.",)]


def test_sequence_may_start_after_one() -> None:
    """Una sección de anexo puede seguir la numeración de la anterior: arranca en 5."""
    provision = _provision(_p("Datos:"), _p("a" * 80, "5."), _p("b" * 80, "6."), label="C - Datos")

    parts = split_provision(provision, max_chars=120)

    assert [labels for labels, _ in parts] == [("5.",), ("6.",)]


def test_oversized_inciso_is_split_repeating_its_first_paragraph() -> None:
    provision = _provision(
        _p("ARTÍCULO 14.- Casos:"),
        _p("Comprobantes de compra:", "a)"),
        *(_p("punto " * 10, f"{n}.") for n in range(1, 5)),
    )

    parts = split_provision(provision, max_chars=200)

    assert len(parts) > 1
    assert all(labels == ("a)",) for labels, _ in parts)
    assert all("a) Comprobantes de compra:" in text for _, text in parts)


def test_long_lead_goes_alone_and_only_its_first_paragraph_repeats() -> None:
    provision = _provision(
        _p("ARTÍCULO 5°.- Encabezado."),
        _p("explicación " * 20),
        _p("uno " * 10, "a)"),
        _p("dos " * 10, "b)"),
    )

    parts = split_provision(provision, max_chars=300)

    assert parts[0] == ((), "ARTÍCULO 5°.- Encabezado.\n" + "explicación " * 20)
    assert all(text.startswith("ARTÍCULO 5°.- Encabezado.\na)") for _, text in parts[1:])


def test_provision_without_incisos_stays_whole_even_if_long() -> None:
    provision = _provision(_p("x" * 500))

    assert split_provision(provision, max_chars=100) == [((), "x" * 500)]


def test_build_fragments_numbers_them_and_keeps_context() -> None:
    amendment = Amendment(norm="RG 5893/2026", published_on=date(2026, 8, 31))
    provisions = [
        Provision(
            label="Artículo 1°",
            headings=("TÍTULO I",),
            paragraphs=(_p("ARTÍCULO 1°.- Texto."),),
            amendments=(amendment,),
        ),
        Provision(
            label="A - ALCANCE",
            headings=("ANEXO II",),
            paragraphs=(_p("1. Uno"),),
            annex="Anexo II",
        ),
    ]

    fragments = build_fragments(RG_4291, provisions)

    assert [fragment.position for fragment in fragments] == [0, 1]
    assert fragments[0].amendments == (amendment,)
    assert fragments[0].citation == "RG 4291/2018, Artículo 1°"
    assert fragments[1].citation == "RG 4291/2018, Anexo II, A - ALCANCE"


def test_build_fragments_rejects_non_positive_size() -> None:
    with pytest.raises(ValueError, match="positivo"):
        build_fragments(RG_4291, [], max_chars=0)


@pytest.mark.parametrize(
    ("incisos", "expected"),
    [
        (("a)",), "RG 4291/2018, Artículo 8°, inciso a)"),
        (("a)", "b)"), "RG 4291/2018, Artículo 8°, incisos a) y b)"),
        (("a)", "b)", "c)"), "RG 4291/2018, Artículo 8°, incisos a) a c)"),
        (("2.",), "RG 4291/2018, Artículo 8°, punto 2."),
        (("2.", "5."), "RG 4291/2018, Artículo 8°, puntos 2. y 5."),
    ],
)
def test_citation_names_incisos_and_points(incisos: tuple[str, ...], expected: str) -> None:
    fragment = Fragment(
        norm=RG_4291,
        position=0,
        provision="Artículo 8°",
        annex=None,
        incisos=incisos,
        headings=(),
        text="",
        amendments=(),
    )

    assert fragment.citation == expected


def _fragment(text: str = "ARTÍCULO 1°.- Texto.", provision: str = "Artículo 1°") -> Fragment:
    return Fragment(
        norm=RG_4291,
        position=0,
        provision=provision,
        annex=None,
        incisos=(),
        headings=("TÍTULO I",),
        text=text,
        amendments=(Amendment(norm="RG 5893/2026", published_on=date(2026, 8, 31)),),
    )


def test_fragments_sha256_is_stable() -> None:
    assert fragments_sha256([_fragment()]) == fragments_sha256([_fragment()])


@pytest.mark.parametrize(
    "changed",
    [
        _fragment(text="ARTÍCULO 1°.- Otro texto."),
        _fragment(provision="Artículo 2°"),
        replace(_fragment(), in_force=False),
    ],
    ids=["texto", "cita", "vigencia"],
)
def test_fragments_sha256_changes_with_text_or_citation(changed: Fragment) -> None:
    assert fragments_sha256([changed]) != fragments_sha256([_fragment()])


def test_fragment_text_sha256_hashes_only_the_text() -> None:
    assert _fragment().text_sha256 == _fragment(provision="Artículo 9°").text_sha256


def test_fragments_inherit_the_validity_of_their_provision() -> None:
    repealed = Provision(
        label="Artículo 27°",
        headings=(),
        paragraphs=(_p("ARTÍCULO 27.- (Artículo derogado por art. 3° de la RG 5866/2026.)"),),
        in_force=False,
    )

    [fragment] = build_fragments(RG_4291, [repealed])

    assert not fragment.in_force
    assert build_fragments(RG_4291, [_provision(_p("ARTÍCULO 8°.- Pautas."))])[0].in_force
