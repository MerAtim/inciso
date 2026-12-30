import pytest

from inciso.normativa.application.search_normativa import SearchMode, SearchNormativa
from inciso.normativa.domain.glossary import Glossary, GlossaryEntry
from tests.evaluation_fakes import FakeEmbeddingModel
from tests.search_fakes import FakeFragmentIndex, stored

pytestmark = pytest.mark.anyio

QUESTION = "¿Quién emite factura C?"
MODEL = FakeEmbeddingModel({QUESTION: (1.0, 0.0)})
FRAGMENTS = [stored(1, "Artículo 1°"), stored(2, "Artículo 2°"), stored(3, "Artículo 3°")]


def index() -> FakeFragmentIndex:
    return FakeFragmentIndex(
        FRAGMENTS,
        semantic=[(1, 0.9), (2, 0.8)],
        lexical={QUESTION: [2, 3]},
    )


async def test_hybrid_puts_first_what_both_searches_found() -> None:
    hits = await SearchNormativa(MODEL, index()).execute(QUESTION, limit=10)

    assert [hit.fragment.id for hit in hits] == [2, 1, 3]
    assert [hit.similarity for hit in hits] == [0.8, 0.9, None]


async def test_semantic_mode_does_not_use_words() -> None:
    search = SearchNormativa(MODEL, index(), mode=SearchMode.SEMANTIC)

    hits = await search.execute(QUESTION, limit=10)

    assert [hit.fragment.id for hit in hits] == [1, 2]


async def test_lexical_mode_does_not_embed_the_question() -> None:
    fake = index()
    search = SearchNormativa(FakeEmbeddingModel({}), fake, mode=SearchMode.LEXICAL)

    hits = await search.execute(QUESTION, limit=10)

    assert [hit.fragment.id for hit in hits] == [2, 3]
    assert fake.queries == []
    assert all(hit.similarity is None for hit in hits)


async def test_limit_and_candidates_are_respected() -> None:
    fake = index()
    search = SearchNormativa(MODEL, fake, candidates=7)

    hits = await search.execute(QUESTION, limit=1)

    assert [hit.fragment.id for hit in hits] == [2]
    assert fake.limits == [7, 7]


async def test_a_fragment_gone_from_the_base_is_skipped() -> None:
    fake = FakeFragmentIndex([stored(2, "Artículo 2°")], semantic=[(1, 0.9), (2, 0.8)])
    search = SearchNormativa(MODEL, fake, mode=SearchMode.SEMANTIC)

    assert [hit.fragment.id for hit in await search.execute(QUESTION, limit=10)] == [2]


def test_candidates_must_be_positive() -> None:
    with pytest.raises(ValueError, match="al menos 1"):
        SearchNormativa(MODEL, index(), candidates=0)


async def test_searches_without_the_data_of_who_asks() -> None:
    # El modelo falso solo conoce la pregunta limpia, y las palabras se buscan con ella: el
    # nombre y el CUIT no llegan ni al modelo de vectores ni a la base (ADR-0019, LLM02).
    question = "Hola, soy Juana Pérez, CUIT 27-30123456-4, ¿quién emite factura C?"

    hits = await SearchNormativa(MODEL, index()).execute(question, limit=10)

    assert [hit.fragment.id for hit in hits] == [2, 1, 3]


async def test_the_glossary_goes_to_the_words_and_not_to_the_vector() -> None:
    # El modelo falso solo conoce la pregunta sin glosario, y la base solo responde a la
    # pregunta con los términos de la norma (ADR-0020).
    question = "¿Qué factura hace un monotributista?"
    model = FakeEmbeddingModel({question: (1.0, 0.0)})
    fake = FakeFragmentIndex(
        FRAGMENTS,
        semantic=[(1, 0.9)],
        lexical={f"{question} Régimen Simplificado": [3]},
    )
    glossary = Glossary((GlossaryEntry(("monotributista",), ("Régimen Simplificado",), "fe-020"),))

    hits = await SearchNormativa(model, fake, glossary=glossary).execute(question, limit=10)

    assert [hit.fragment.id for hit in hits] == [1, 3]
