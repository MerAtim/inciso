"""Páginas de ejemplo con la forma del portal de normativa, para tests sin red."""

import json

from inciso.normativa.domain.norm import NormReference

RG_4291 = NormReference(
    short_name="RG 4291/2018", number=4291, year=2018, portal_id=313088, topic="Factura electrónica"
)
RG_4290 = NormReference(
    short_name="RG 4290/2018", number=4290, year=2018, portal_id=313087, topic="Comprobantes"
)

ROBOTS_ALLOWING = "User-agent: *\nCrawl-delay: 10\nDisallow: /buscar\n"


def page(
    identifier: str = "Resolución GENERAL 4291/2018",
    *,
    title: str = "TEXTO ACTUALIZADO - Resolución GENERAL 4291/2018 - AFIP | Argentina.gob.ar",
    body: str = (
        "<p>ARTÍCULO 1.- Texto. (Párrafo incorporado por art. 3° de la Resolución General"
        " N° 5893/2026 de la Agencia de Recaudación y Control Aduanero B.O. 31/08/2026."
        " Vigencia: ver art. 5°)</p><p>ARTÍCULO 2.- Otro. (Denominación sustituida por"
        " art. 2º de la Resolución General Nº 5.866/2026 B.O. 29/6/2026.)</p>"
    ),
) -> str:
    metadata = json.dumps({"@type": "Legislation", "legislationIdentifier": identifier})
    return (
        f"<html><head><title>{title}</title>"
        f'<script type="application/ld+json">{metadata}</script></head>'
        f"<body>{body}</body></html>"
    )
