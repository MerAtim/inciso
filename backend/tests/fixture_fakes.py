"""Un fixture chico para los tests: una norma con un artículo vigente y uno derogado."""

from dataclasses import replace
from datetime import UTC, date, datetime

from inciso.evaluation.infrastructure.corpus_fixture import CorpusFixture, FixtureNorm
from inciso.normativa.domain.fragment import Paragraph, Provision, build_fragments
from inciso.normativa.domain.norm import Amendment, NormReference

MODEL = "modelo-de-prueba"
QUESTION = "¿Cómo se cosechan las zanahorias?"


def small_fixture(portal_id: int = 9_400_000, text: str = "Las zanahorias.") -> CorpusFixture:
    reference = NormReference(
        short_name=f"RG {portal_id}/2026",
        number=portal_id,
        year=2026,
        portal_id=portal_id,
        topic="Prueba",
    )
    provisions = [
        Provision(label="Artículo 1°", headings=("HORTALIZAS",), paragraphs=(Paragraph(text),)),
        Provision(label="Artículo 2°", headings=(), paragraphs=(Paragraph("Derogado."),)),
    ]
    vigente, derogado = build_fragments(reference, provisions)
    norm = FixtureNorm(
        reference=reference,
        source_url=f"https://example.test/{portal_id}",
        retrieved_at=datetime(2026, 12, 26, tzinfo=UTC),
        text_sha256="a" * 64,
        last_amendment=Amendment("RG 5893/2026", date(2026, 8, 31)),
        fragments=(vigente, replace(derogado, in_force=False)),
        vectors=((0.5, 0.25), None),
    )
    return CorpusFixture(model=MODEL, norms=(norm,), queries={QUESTION: (1.0, 0.0)})
