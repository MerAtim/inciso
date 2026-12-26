import json

import pytest

from inciso.evaluation.infrastructure.corpus_fixture import (
    ATTRIBUTION,
    FixtureEmbeddingModel,
    FixtureError,
    decode_vector,
    encode_vector,
    from_json,
    to_json,
)
from inciso.normativa.application.embedding_model import EmbeddingError
from tests.fixture_fakes import MODEL, QUESTION, small_fixture

pytestmark = pytest.mark.anyio


def test_vectors_survive_the_round_trip_in_float32() -> None:
    values = (0.1, -2.5, 3.0)

    decoded = decode_vector(encode_vector(values))

    assert decoded == pytest.approx(values, rel=1e-7)


@pytest.mark.parametrize("encoded", ["", "AAA="])
def test_a_badly_encoded_vector_is_rejected(encoded: str) -> None:
    with pytest.raises(FixtureError):
        decode_vector(encoded)


def test_the_fixture_survives_the_round_trip_with_its_attribution() -> None:
    fixture = small_fixture()

    text = to_json(fixture, {QUESTION: "p-001"})
    loaded = from_json(text)

    assert loaded == fixture
    document = json.loads(text)
    assert document["attribution"] == ATTRIBUTION
    assert "Creative Commons Atribución 4.0" in ATTRIBUTION
    assert document["questions"][0]["id"] == "p-001"
    assert text.endswith("}\n")


def test_another_format_version_is_rejected() -> None:
    document = json.loads(to_json(small_fixture(), {}))
    document["version"] = 99

    with pytest.raises(FixtureError, match="Versión de fixture 99"):
        from_json(json.dumps(document))


@pytest.mark.parametrize("text", ["no es json", "{}", '{"version": 1}'])
def test_a_broken_fixture_is_rejected(text: str) -> None:
    with pytest.raises(FixtureError, match="Fixture inválido"):
        from_json(text)


async def test_the_model_answers_known_questions_from_the_fixture() -> None:
    model = FixtureEmbeddingModel(small_fixture())

    embedding = await model.embed_query(QUESTION)

    assert model.name == MODEL
    assert embedding.model == MODEL
    assert embedding.values == (1.0, 0.0)


async def test_an_unknown_question_asks_to_regenerate_the_fixture() -> None:
    with pytest.raises(EmbeddingError, match="export_fixture"):
        await FixtureEmbeddingModel(small_fixture()).embed_query("¿Otra?")


async def test_the_model_does_not_embed_documents() -> None:
    with pytest.raises(EmbeddingError):
        await FixtureEmbeddingModel(small_fixture()).embed_documents(["texto"])
