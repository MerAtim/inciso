"""Las trazas de cada consulta (ADR-0016): un tramo por paso, y nunca la pregunta."""

import io
import json
from collections.abc import Sequence

import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode, Tracer

from inciso.answering.application.answer_question import (
    AnswerQuestion,
    NotFound,
    NotFoundReason,
)
from inciso.answering.application.find_fragments import FindFragments
from inciso.answering.application.language_model import LanguageModelError
from inciso.config import Settings
from inciso.main import create_app
from inciso.normativa.application.embedding_model import EmbeddingError
from inciso.normativa.application.search_normativa import SearchNormativa, StoredFragment
from inciso.normativa.domain.embedding import Embedding
from inciso.tracing import (
    TRACER_NAME,
    TracedAnswerer,
    TracedEmbeddingModel,
    TracedFinder,
    TracedFragmentIndex,
    TracedLanguageModel,
    TracedSearch,
    tracer_provider,
)
from tests.fakes import FakeProbe
from tests.language_fakes import FakeLanguageModel
from tests.search_fakes import FakeFragmentIndex

pytestmark = pytest.mark.anyio

# Una pregunta con datos personales: no tiene que aparecer en ningún tramo.
QUESTION = "Soy Juana Pérez, CUIT 27-12345678-9: ¿cuántos días tengo para pedir el CAE?"
ANSWER = "Cinco días corridos desde la fecha del comprobante."
FRAGMENT = StoredFragment(
    1,
    "RG 4291/2018",
    "Artículo 9°",
    None,
    (),
    "El pedido del C.A.E. puede hacerse dentro de los CINCO (5) días corridos.",
    "https://www.argentina.gob.ar/normativa/nacional/resoluci%C3%B3n-4291-2018-312759",
)
OUTPUT = json.dumps(
    {
        "found": True,
        "answer": ANSWER,
        "citations": [{"fragment": 1, "quote": "cinco (5) días corridos"}],
    }
)


class FakeEmbeddingModel:
    def __init__(self, error: Exception | None = None) -> None:
        self._error = error

    @property
    def name(self) -> str:
        return "vectores-falso"

    async def embed_documents(self, texts: Sequence[str]) -> list[Embedding]:
        return [Embedding(self.name, (1.0,)) for _ in texts]

    async def embed_query(self, text: str) -> Embedding:
        if self._error is not None:
            raise self._error
        return Embedding(self.name, (1.0,))


class FixedAnswerer:
    async def execute(self, question: str) -> NotFound:
        return NotFound(NotFoundReason.NO_RELEVANT_FRAGMENT)


@pytest.fixture
def exporter() -> InMemorySpanExporter:
    return InMemorySpanExporter()


@pytest.fixture
def tracer(exporter: InMemorySpanExporter) -> Tracer:
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    return provider.get_tracer(TRACER_NAME)


def search(tracer: Tracer, embeddings: FakeEmbeddingModel | None = None) -> TracedSearch:
    index = FakeFragmentIndex([FRAGMENT], semantic=[(1, 0.8)], lexical={QUESTION: [1]})
    inner = SearchNormativa(
        TracedEmbeddingModel(embeddings or FakeEmbeddingModel(), tracer),
        TracedFragmentIndex(index, tracer),
    )
    return TracedSearch(inner, tracer)


def answerer(
    tracer: Tracer,
    outputs: Sequence[str | LanguageModelError] = (OUTPUT,),
    embeddings: FakeEmbeddingModel | None = None,
) -> TracedAnswerer:
    model = TracedLanguageModel(FakeLanguageModel(outputs), tracer)
    return TracedAnswerer(AnswerQuestion(search(tracer, embeddings), model), tracer)


def by_name(spans: Sequence[ReadableSpan]) -> dict[str, ReadableSpan]:
    return {span.name: span for span in spans}


def everything_in(span: ReadableSpan) -> str:
    """Todo lo que un tramo deja salir: nombre, atributos, eventos y estado."""
    events = [(e.name, dict(e.attributes or {})) for e in span.events]
    return repr((span.name, dict(span.attributes or {}), events, span.status.description))


async def test_a_query_leaves_one_span_per_step(
    tracer: Tracer, exporter: InMemorySpanExporter
) -> None:
    await answerer(tracer).execute(QUESTION)

    spans = by_name(exporter.get_finished_spans())
    assert set(spans) == {
        "inciso.consulta",
        "inciso.busqueda",
        "inciso.vector_de_la_pregunta",
        "inciso.busqueda_por_vectores",
        "inciso.busqueda_por_palabras",
        "inciso.lectura_de_fragmentos",
        "inciso.modelo_de_lenguaje",
    }
    root = spans["inciso.consulta"]
    assert root.parent is None
    assert spans["inciso.busqueda"].parent == root.context
    assert spans["inciso.modelo_de_lenguaje"].parent == root.context
    for step in ("vector_de_la_pregunta", "busqueda_por_vectores", "busqueda_por_palabras"):
        assert spans[f"inciso.{step}"].parent == spans["inciso.busqueda"].context
    assert all(span.end_time is not None for span in spans.values())


async def test_each_span_carries_what_serves_to_operate(
    tracer: Tracer, exporter: InMemorySpanExporter
) -> None:
    await answerer(tracer).execute(f"  {QUESTION}  ")

    spans = by_name(exporter.get_finished_spans())
    assert spans["inciso.consulta"].attributes == {
        "inciso.entrada": "http",
        "inciso.caracteres": len(QUESTION),
        "inciso.resultado": "respondida",
        "inciso.citas": 1,
    }
    assert spans["inciso.busqueda"].attributes == {
        "inciso.limite": 5,
        "inciso.fragmentos": 1,
        "inciso.parecido_maximo": 0.8,
    }
    assert spans["inciso.vector_de_la_pregunta"].attributes == {
        "gen_ai.operation.name": "embeddings",
        "gen_ai.request.model": "vectores-falso",
    }
    assert spans["inciso.busqueda_por_vectores"].attributes == {
        "inciso.limite": 50,
        "inciso.encontrados": 1,
    }
    assert spans["inciso.lectura_de_fragmentos"].attributes == {"inciso.pedidos": 1}
    assert spans["inciso.modelo_de_lenguaje"].attributes == {
        "gen_ai.operation.name": "chat",
        "gen_ai.request.model": "falso",
        "inciso.caracteres_de_salida": len(OUTPUT),
    }


async def test_no_span_contains_the_question_nor_the_answer(
    tracer: Tracer, exporter: InMemorySpanExporter
) -> None:
    """LLM02: la pregunta puede traer datos personales, y la respuesta los repite."""
    await answerer(tracer).execute(QUESTION)

    spans = exporter.get_finished_spans()
    assert spans
    for span in spans:
        content = everything_in(span)
        for secret in ("Juana", "27-12345678-9", "cuántos días", ANSWER, FRAGMENT.text):
            assert secret not in content, span.name


async def test_a_not_found_records_its_reason(
    tracer: Tracer, exporter: InMemorySpanExporter
) -> None:
    await answerer(tracer, outputs=(LanguageModelError(f"falló con {QUESTION}"),)).execute(QUESTION)

    spans = by_name(exporter.get_finished_spans())
    assert spans["inciso.consulta"].attributes is not None
    assert spans["inciso.consulta"].attributes["inciso.resultado"] == "no_encontre"
    assert spans["inciso.consulta"].attributes["inciso.motivo"] == "el_modelo_fallo"


async def test_a_failure_records_its_type_but_not_its_message(
    tracer: Tracer, exporter: InMemorySpanExporter
) -> None:
    """El mensaje de un error puede repetir lo que se pidió: solo se guarda el tipo."""
    failing = FakeEmbeddingModel(EmbeddingError(f"no pude con {QUESTION}"))
    model = TracedLanguageModel(FakeLanguageModel(()), tracer)
    with pytest.raises(EmbeddingError):
        await TracedAnswerer(AnswerQuestion(search(tracer, failing), model), tracer).execute(
            QUESTION
        )

    spans = by_name(exporter.get_finished_spans())
    for name in ("inciso.consulta", "inciso.busqueda", "inciso.vector_de_la_pregunta"):
        assert spans[name].status.status_code is StatusCode.ERROR
        assert spans[name].attributes is not None
        assert spans[name].attributes["error.type"] == "EmbeddingError"
        assert spans[name].events == ()
        assert "Juana" not in everything_in(spans[name])


async def test_a_search_by_mcp_has_its_own_root(
    tracer: Tracer, exporter: InMemorySpanExporter
) -> None:
    finder = TracedFinder(FindFragments(search(tracer)), tracer)

    fragments = await finder.execute(QUESTION, 3)

    spans = by_name(exporter.get_finished_spans())
    assert fragments == [FRAGMENT]
    assert spans["inciso.consulta"].attributes == {
        "inciso.entrada": "mcp",
        "inciso.caracteres": len(QUESTION),
        "inciso.limite": 3,
        "inciso.resultado": "encontrada",
        "inciso.fragmentos": 1,
    }
    assert spans["inciso.busqueda"].parent == spans["inciso.consulta"].context
    assert "Juana" not in "".join(everything_in(span) for span in spans.values())


async def test_the_embedding_wrapper_passes_documents_through(tracer: Tracer) -> None:
    model = TracedEmbeddingModel(FakeEmbeddingModel(), tracer)

    vectors = await model.embed_documents(["uno", "dos"])

    assert len(vectors) == 2


def test_tracing_is_off_by_default(settings: Settings) -> None:
    assert tracer_provider(settings) is None


def test_console_traces_go_to_the_given_stream(settings: Settings) -> None:
    """En el servidor MCP la salida estándar es del protocolo: la consola es la de errores."""
    stream = io.StringIO()
    provider = tracer_provider(settings.model_copy(update={"tracing": "console"}), console=stream)
    assert provider is not None

    with provider.get_tracer(TRACER_NAME).start_as_current_span("inciso.consulta"):
        pass
    provider.shutdown()

    assert '"name": "inciso.consulta"' in stream.getvalue()
    assert '"service.name": "inciso"' in stream.getvalue()


def test_otlp_traces_get_a_provider(settings: Settings) -> None:
    provider = tracer_provider(settings.model_copy(update={"tracing": "otlp"}))

    assert provider is not None
    provider.shutdown()


def test_the_endpoint_traces_each_query(settings: Settings) -> None:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    app = create_app(
        settings,
        database_probe=FakeProbe(reachable=True),
        model_server_probe=FakeProbe(reachable=True),
        answer_question=FixedAnswerer(),
        traces=provider,
    )

    with TestClient(app) as client:
        client.post("/api/consultas", json={"question": QUESTION})

    (span,) = exporter.get_finished_spans()
    assert span.name == "inciso.consulta"
    assert span.attributes is not None
    assert span.attributes["inciso.entrada"] == "http"
