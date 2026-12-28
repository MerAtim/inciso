"""Trazas de cada consulta con OpenTelemetry (ADR-0016).

Cada puerto se envuelve con una versión que abre un tramo alrededor de la llamada: los casos
de uso no cambian y no saben que hay trazas. Los tramos llevan lo que sirve para operar, como
el registro, y nunca el texto de la pregunta ni de la respuesta (ADR-0010, LLM02). De un
error solo se guarda su tipo: el mensaje podría repetir lo que se pidió.

Solo se exportan tramos propios. FastAPI y el SDK de MCP también crean los suyos, pero usan el
proveedor global, que acá no se configura: no se controla qué guardan.
"""

import sys
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from importlib.metadata import version
from typing import TextIO

from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
    SimpleSpanProcessor,
)
from opentelemetry.trace import Span, StatusCode, Tracer
from opentelemetry.util.types import AttributeValue

from inciso.answering.api.mcp_tools import Finder
from inciso.answering.api.router import Answerer
from inciso.answering.application.answer_question import (
    Answer,
    NotFound,
    Search,
    max_similarity,
)
from inciso.answering.application.language_model import LanguageModel
from inciso.config import Settings
from inciso.normativa.application.embedding_model import EmbeddingModel
from inciso.normativa.application.search_normativa import (
    FragmentIndex,
    SearchHit,
    StoredFragment,
)
from inciso.normativa.domain.embedding import Embedding

TRACER_NAME = "inciso"


def tracer_provider(settings: Settings, *, console: TextIO = sys.stderr) -> TracerProvider | None:
    """El proveedor de tramos según la configuración; None si las trazas están apagadas. La
    consola es la salida de errores: en el servidor MCP, la estándar es del protocolo."""
    if settings.tracing == "off":
        return None
    resource = Resource.create({"service.name": "inciso", "service.version": version("inciso")})
    provider = TracerProvider(resource=resource)
    if settings.tracing == "console":
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter(out=console)))
    else:
        exporter = OTLPSpanExporter(endpoint=str(settings.otlp_endpoint))
        provider.add_span_processor(BatchSpanProcessor(exporter))
    return provider


@contextmanager
def _span(
    tracer: Tracer, name: str, attributes: Mapping[str, AttributeValue] | None = None
) -> Iterator[Span]:
    """Un tramo que, si la llamada falla, guarda el tipo de error y no su mensaje."""
    with tracer.start_as_current_span(
        name, attributes=attributes, record_exception=False, set_status_on_exception=False
    ) as span:
        try:
            yield span
        except Exception as exc:
            span.set_attribute("error.type", type(exc).__qualname__)
            span.set_status(StatusCode.ERROR)
            raise


class TracedEmbeddingModel:
    def __init__(self, inner: EmbeddingModel, tracer: Tracer) -> None:
        self._inner = inner
        self._tracer = tracer

    @property
    def name(self) -> str:
        return self._inner.name

    async def embed_documents(self, texts: Sequence[str]) -> list[Embedding]:
        return await self._inner.embed_documents(texts)

    async def embed_query(self, text: str) -> Embedding:
        attributes = {"gen_ai.operation.name": "embeddings", "gen_ai.request.model": self.name}
        with _span(self._tracer, "inciso.vector_de_la_pregunta", attributes):
            return await self._inner.embed_query(text)


class TracedFragmentIndex:
    def __init__(self, inner: FragmentIndex, tracer: Tracer) -> None:
        self._inner = inner
        self._tracer = tracer

    async def semantic(self, query: Embedding, limit: int) -> list[tuple[int, float]]:
        with _span(self._tracer, "inciso.busqueda_por_vectores", {"inciso.limite": limit}) as span:
            found = await self._inner.semantic(query, limit)
            span.set_attribute("inciso.encontrados", len(found))
            return found

    async def lexical(self, text: str, limit: int) -> list[int]:
        with _span(self._tracer, "inciso.busqueda_por_palabras", {"inciso.limite": limit}) as span:
            found = await self._inner.lexical(text, limit)
            span.set_attribute("inciso.encontrados", len(found))
            return found

    async def fetch(self, ids: Sequence[int]) -> list[StoredFragment]:
        with _span(self._tracer, "inciso.lectura_de_fragmentos", {"inciso.pedidos": len(ids)}):
            return await self._inner.fetch(ids)


class TracedSearch:
    def __init__(self, inner: Search, tracer: Tracer) -> None:
        self._inner = inner
        self._tracer = tracer

    async def execute(self, question: str, limit: int) -> list[SearchHit]:
        with _span(self._tracer, "inciso.busqueda", {"inciso.limite": limit}) as span:
            hits = await self._inner.execute(question, limit)
            span.set_attribute("inciso.fragmentos", len(hits))
            span.set_attribute("inciso.parecido_maximo", round(max_similarity(hits), 3))
            return hits


class TracedLanguageModel:
    def __init__(self, inner: LanguageModel, tracer: Tracer) -> None:
        self._inner = inner
        self._tracer = tracer

    @property
    def name(self) -> str:
        return self._inner.name

    async def complete(self, system: str, user: str, *, schema: Mapping[str, object]) -> str:
        attributes = {"gen_ai.operation.name": "chat", "gen_ai.request.model": self.name}
        with _span(self._tracer, "inciso.modelo_de_lenguaje", attributes) as span:
            output = await self._inner.complete(system, user, schema=schema)
            span.set_attribute("inciso.caracteres_de_salida", len(output))
            return output


class TracedAnswerer:
    """El tramo raíz de una consulta por el endpoint."""

    def __init__(self, inner: Answerer, tracer: Tracer) -> None:
        self._inner = inner
        self._tracer = tracer

    async def execute(self, question: str) -> Answer | NotFound:
        attributes: dict[str, AttributeValue] = {
            "inciso.entrada": "http",
            "inciso.caracteres": len(question.strip()),
        }
        with _span(self._tracer, "inciso.consulta", attributes) as span:
            result = await self._inner.execute(question)
            if isinstance(result, NotFound):
                span.set_attribute("inciso.resultado", "no_encontre")
                span.set_attribute("inciso.motivo", result.reason.value)
            else:
                span.set_attribute("inciso.resultado", "respondida")
                span.set_attribute("inciso.citas", len(result.sources))
            return result


class TracedFinder:
    """El tramo raíz de una búsqueda por MCP."""

    def __init__(self, inner: Finder, tracer: Tracer) -> None:
        self._inner = inner
        self._tracer = tracer

    async def execute(self, question: str, count: int) -> list[StoredFragment]:
        attributes: dict[str, AttributeValue] = {
            "inciso.entrada": "mcp",
            "inciso.caracteres": len(question.strip()),
            "inciso.limite": count,
        }
        with _span(self._tracer, "inciso.consulta", attributes) as span:
            fragments = await self._inner.execute(question, count)
            span.set_attribute("inciso.resultado", "encontrada" if fragments else "no_encontre")
            span.set_attribute("inciso.fragmentos", len(fragments))
            return fragments
