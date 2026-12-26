"""El HTML de estos tests copia la forma de las páginas reales de InfoLEG en sus dos formatos:
párrafos separados por <br> (RG 4291) y párrafos <p> con el artículo en negrita (RG 1415)."""

from datetime import UTC, date, datetime

import pytest

from inciso.normativa.application.download_corpus import NormSourceError
from inciso.normativa.domain.norm import Amendment, DownloadedNorm
from inciso.normativa.infrastructure.infoleg_parser import (
    MAX_HEADING_CHARS,
    InfolegProvisionParser,
    parse_provisions,
)
from tests.normativa_pages import RG_4291

FOOTER = '<div class="acerca">Acerca de esta norma</div><p>Términos y condiciones</p>'


def _page(body: str) -> str:
    return (
        '<html><body><div class="infoleg-norma-body infoleg-mode-actualizado">'
        f"{body}</div>{FOOTER}</body></html>"
    )


BR_FORMAT = _page(
    "Resolución General 4291<br><br> VISTO la Resolución General N° 2.485, y<br><br>"
    " CONSIDERANDO:<br><br> Que corresponde sustituirla.<br><br> RESUELVE:<br><br>"
    " TÍTULO I<br><br> RÉGIMEN ESPECIAL PARA LA EMISIÓN DE COMPROBANTES<br><br>"
    " A - ALCANCE GENERAL DEL RÉGIMEN<br><br>"
    " ARTÍCULO 1°.- Establécese un régimen especial.<br><br>"
    " - Emisión. Aspectos generales<br><br>"
    " ARTÍCULO 2°.- Se deberán observar las pautas:<br><br>"
    " a) Facturas.<br><br> b) Notas de crédito.<br><br>"
    "<i>(Inciso sustituido por art. 1° inc. a) de la Resolución General Nº 5866/2026 de la"
    " Agencia de Recaudación y Control Aduanero B.O. 29/6/2026.)</i><br><br>"
    " - CUIT del emisor (11 caracteres)<br><br>"
    " Los datos se informan en el orden indicado.<br><br>"
    " ARTÍCULO 3°.- Comuníquese, publíquese y archívese. Leandro Germán Cuccioli<br><br>"
    " Firma que no debe entrar<br><br>"
    " e. 03/08/2018 N° 56148/18 v. 03/08/2018<br><br>"
    "<i>( Nota Infoleg: Los anexos han sido extraídos de la edición web)</i><br><br>"
    " ANEXO II (Artículos 17 y 19)<br><br> A - ALCANCE<br><br>"
    " 1. Los titulares de puntos de venta.<br><br> IF-2018-00069305-AFIP-DVCOTA#SDGCTI"
)

P_FORMAT = _page(
    '<p style="text-align: justify">Administración Federal de Ingresos Públicos</p>'
    "<p>TITULO I</p><p>EMISION DE COMPROBANTES</p>"
    "<p><strong>Art. 10. </strong>— No son comprobantes válidos como factura:</p>"
    "<p>a) Los documentos no fiscales.</p><p>b) Remitos.</p>"
    "<p>TITULO III</p>"
    "<p><i>(Título derogado por art. 18 punto 4. de la Resolución General N° 4597/2019"
    " de la AFIP B.O. 01/10/2019.)</i></p>"
    "<p><strong>Art. 47 bis. </strong>— Se deberá informar el punto de emisión.</p>"
    "<p><strong>Art. 68. </strong>— De forma.</p>"
    "<p>ANEXO I - RESOLUCION GENERAL N° 1415</p><p>A - EXCEPCIONES</p>"
    "<p>1. Agentes de bolsa.</p>"
    "<table><tr><td><p>TIPO</p></td><td><p>ORIGINAL</p></td></tr></table>"
    "<p>ANEXO VI - RESOLUCION GENERAL N° 1415</p>"
    "<p><i>(Anexo derogado por art. 18 punto 14. de la Resolución General N° 4597/2019"
    " de la AFIP B.O. 01/10/2019.)</i></p>"
    "<p>Antecedentes normativos - Artículo 23, incorporado por la Resolución General"
    " N° 5824/2026 B.O. 13/2/2026.</p>"
    # El índice final repite los anexos ya leídos: desde ahí no se lee más.
    "<p>ANEXO I</p><p>A - EXCEPCIONES A LA OBLIGACION</p>"
    '<table><tr><td><p>- Comprobantes no válidos</p></td><td><p style="text-align: right">'
    "Art. 36 </p></td></tr></table>"
)


def test_br_format_reads_articles_headings_and_notes() -> None:
    provisions = parse_provisions(BR_FORMAT)

    assert [(p.annex, p.label) for p in provisions] == [
        (None, "Artículo 1°"),
        (None, "Artículo 2°"),
        (None, "Artículo 3°"),
        ("Anexo II", "A - ALCANCE"),
    ]
    first, second, closing, annex = provisions
    assert first.headings == (
        "TÍTULO I - RÉGIMEN ESPECIAL PARA LA EMISIÓN DE COMPROBANTES",
        "A - ALCANCE GENERAL DEL RÉGIMEN",
    )
    # El subtítulo con guion que precede a un artículo es un encabezado...
    assert second.headings[-1] == "- Emisión. Aspectos generales"
    # ...pero un guion dentro del artículo es contenido.
    assert second.paragraphs[-2].text == "- CUIT del emisor (11 caracteres)"
    assert [p.label for p in second.paragraphs] == [None, "a)", "b)", None, None]
    assert second.amendments == (Amendment(norm="RG 5866/2026", published_on=date(2026, 6, 29)),)
    assert "Firma que no debe entrar" not in closing.text
    assert annex.text == "1. Los titulares de puntos de venta."
    assert annex.headings == ("ANEXO II (Artículos 17 y 19)",)


def test_br_format_skips_the_preamble() -> None:
    texts = " ".join(p.text for p in parse_provisions(BR_FORMAT))

    assert "CONSIDERANDO" not in texts
    assert "VISTO" not in texts


def test_p_format_reads_short_articles_and_tables() -> None:
    provisions = parse_provisions(P_FORMAT)

    assert [(p.annex, p.label) for p in provisions] == [
        (None, "Artículo 10°"),
        (None, "Artículo 47° bis"),
        (None, "Artículo 68°"),
        ("Anexo I", "A - EXCEPCIONES"),
    ]
    assert provisions[0].headings == ("TITULO I - EMISION DE COMPROBANTES",)
    assert provisions[1].headings == ("TITULO III",)
    assert provisions[3].text == "1. Agentes de bolsa.\nTIPO | ORIGINAL"


def test_p_format_ignores_history_and_the_final_index() -> None:
    texts = " ".join(p.text for p in parse_provisions(P_FORMAT))

    assert "Antecedentes normativos" not in texts
    assert "Art. 36" not in texts
    assert "OBLIGACION" not in texts


def test_a_chapter_numbered_with_a_letter_is_a_heading() -> None:
    page = _page(
        "<p><strong>Art. 6. </strong>— No será de aplicación la excepción.</p>"
        "<p>CAPITULO D - EXCEPCION A LA OBLIGACION DE REGISTRACION</p>"
        "<p><strong>Art. 7. </strong>— Quedan exceptuados.</p>"
    )

    first, second = parse_provisions(page)

    assert "CAPITULO" not in first.text
    assert second.headings == ("CAPITULO D - EXCEPCION A LA OBLIGACION DE REGISTRACION",)


def test_a_long_chapter_keeps_its_name_without_the_amendment_note() -> None:
    name = "CAPITULO G - " + "AUTOIMPRESION DE DATOS " * 7
    page = _page(
        "<p><strong>Art. 19. </strong>— Medidas mínimas.</p>"
        f"<p>{name}. (Denominación del capítulo sustituido por art. 1° pto. 9 de la"
        " Resolución General N° 3666/2014 de la AFIP B.O. 4/9/2014.)</p>"
        "<p><strong>Art. 20. </strong>— Autoimpresión.</p>"
    )

    first, second = parse_provisions(page)

    assert len(name) > MAX_HEADING_CHARS
    assert "CAPITULO" not in first.text
    assert second.headings == (name.strip(),)
    assert second.amendments == ()


def test_a_repealed_section_is_not_part_of_the_previous_article() -> None:
    note = " Agencia de Recaudación y Control Aduanero" * 4
    page = _page(
        "<p>ARTÍCULO 11.- Se podrá optar por el controlador fiscal.</p>"
        "<p>B - (Capítulo derogado por art. 2° punto 3. de la Resolución General"
        f" N° 5893/2026 de la{note} B.O. 31/08/2026.)</p>"
        "<p>C - CONTINGENCIAS</p>"
        "<p>ARTÍCULO 14.- Ante la falta de funcionamiento.</p>"
    )

    first, second = parse_provisions(page)

    assert first.text == "ARTÍCULO 11.- Se podrá optar por el controlador fiscal."
    assert second.headings == ("C - CONTINGENCIAS",)


def test_rejects_a_page_without_a_norm_body() -> None:
    with pytest.raises(ValueError, match="cuerpo"):
        parse_provisions("<html><body>Otra cosa</body></html>")


def _downloaded(content: str) -> DownloadedNorm:
    return DownloadedNorm(
        reference=RG_4291,
        source_url="https://example.test",
        retrieved_at=datetime(2026, 12, 25, tzinfo=UTC),
        content=content.encode(),
        text="",
        last_amendment=None,
    )


def test_adapter_parses_a_downloaded_norm() -> None:
    assert InfolegProvisionParser().parse(_downloaded(BR_FORMAT))


def test_adapter_reports_unreadable_pages_with_the_norm_name() -> None:
    with pytest.raises(NormSourceError, match="RG 4291/2018: La página no tiene el cuerpo"):
        InfolegProvisionParser().parse(_downloaded("<html>sin cuerpo</html>"))


def test_a_repealed_article_is_kept_but_marked_as_not_in_force() -> None:
    page = _page(
        "<p><strong>Art. 7º </strong>— (Artículo derogado por art. 18 punto 3. de la"
        " Resolución General N° 4597/2019 de la AFIP B.O. 01/10/2019.)</p>"
        "<p><strong>Art. 8º </strong>— Los comprobantes son los siguientes:</p>"
        "<p>2. (Punto derogado por art. 35 de la Resolución General N° 3561/2013.)</p>"
    )

    repealed, partly = parse_provisions(page)

    assert not repealed.in_force
    # Un punto derogado no deroga el artículo entero.
    assert partly.in_force
