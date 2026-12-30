"""Raíz de composición: arma la aplicación y conecta cada puerto con su adaptador."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import version

import httpx2
from fastapi import FastAPI
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.trace import Tracer
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from inciso.answering.api.limits import ConcurrencyLimit, QueryLimits, RateLimiter
from inciso.answering.api.router import Answerer
from inciso.answering.api.router import router as answering_router
from inciso.answering.application.answer_question import AnswerQuestion, Search
from inciso.answering.application.language_model import LanguageModel
from inciso.answering.infrastructure.ollama_language_model import OllamaLanguageModel
from inciso.config import Settings, get_settings
from inciso.health.api.router import router as health_router
from inciso.health.application.check_readiness import (
    CheckReadiness,
    DatabaseProbe,
    ModelServerProbe,
)
from inciso.health.infrastructure.database_probe import SqlAlchemyDatabaseProbe
from inciso.health.infrastructure.ollama_probe import OllamaProbe
from inciso.normativa.application.embedding_model import EmbeddingModel
from inciso.normativa.application.search_normativa import FragmentIndex, SearchNormativa
from inciso.normativa.infrastructure.glossary_file import load_glossary
from inciso.normativa.infrastructure.ollama_embedding_model import (
    OllamaEmbeddingModel,
    prefixes_for,
)
from inciso.normativa.infrastructure.sql_fragment_index import SqlAlchemyFragmentIndex
from inciso.tracing import (
    TRACER_NAME,
    TracedAnswerer,
    TracedEmbeddingModel,
    TracedFragmentIndex,
    TracedLanguageModel,
    TracedSearch,
    tracer_provider,
)
from inciso.web import add_web

API_PREFIX = "/api"


def create_app(
    settings: Settings | None = None,
    *,
    database_probe: DatabaseProbe | None = None,
    model_server_probe: ModelServerProbe | None = None,
    answer_question: Answerer | None = None,
    traces: TracerProvider | None = None,
) -> FastAPI:
    """Crea la aplicación. Los `*_probe`, `answer_question` y `traces` permiten reemplazar
    las dependencias en tests."""
    settings = settings or get_settings()
    traces = traces or tracer_provider(settings)
    tracer = traces.get_tracer(TRACER_NAME) if traces is not None else None

    engine: AsyncEngine | None = None
    ollama_client: httpx2.AsyncClient | None = None

    def get_engine() -> AsyncEngine:
        """La base, creada solo si alguna pieza real la usa."""
        nonlocal engine
        if engine is None:
            url = settings.database_url.get_secret_value()
            engine = create_async_engine(url, pool_pre_ping=True)
        return engine

    def get_ollama_client() -> httpx2.AsyncClient:
        """Ollama, creado solo si alguna pieza real lo usa. Timeout también en el cliente, no
        solo en las sondas: ninguna llamada queda colgada aunque se use sin pasar por
        asyncio.timeout. Los modelos pasan el suyo en cada pedido (ADR-0012)."""
        nonlocal ollama_client
        if ollama_client is None:
            ollama_client = httpx2.AsyncClient(base_url=str(settings.ollama_url), timeout=5.0)
        return ollama_client

    if database_probe is None:
        database_probe = SqlAlchemyDatabaseProbe(get_engine())
    if model_server_probe is None:
        model_server_probe = OllamaProbe(get_ollama_client())
    if answer_question is None:
        answer_question = _answer_question(settings, get_engine(), get_ollama_client(), tracer)
    if tracer is not None:
        answer_question = TracedAnswerer(answer_question, tracer)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        if engine is not None:
            await engine.dispose()
        if ollama_client is not None:
            await ollama_client.aclose()
        if traces is not None:
            traces.shutdown()

    # En producción no se publica la documentación interactiva: menos superficie de ataque.
    docs_enabled = not settings.is_production
    app = FastAPI(
        title="Inciso API",
        version=version("inciso"),
        lifespan=lifespan,
        openapi_url=f"{API_PREFIX}/openapi.json" if docs_enabled else None,
        docs_url=f"{API_PREFIX}/docs" if docs_enabled else None,
        redoc_url=None,
    )
    app.state.check_readiness = CheckReadiness(database_probe, model_server_probe)
    app.state.answer_question = answer_question
    app.state.query_limits = QueryLimits(
        RateLimiter(settings.rate_limit_requests, settings.rate_limit_window_seconds),
        ConcurrencyLimit(settings.max_concurrent_queries),
    )
    app.include_router(health_router, prefix=API_PREFIX)
    app.include_router(answering_router, prefix=API_PREFIX)
    add_web(app, docs_url=app.docs_url)
    return app


def _answer_question(
    settings: Settings, engine: AsyncEngine, client: httpx2.AsyncClient, tracer: Tracer | None
) -> AnswerQuestion:
    name = settings.embedding_model
    embeddings: EmbeddingModel = OllamaEmbeddingModel(client, name, prefixes=prefixes_for(name))
    index: FragmentIndex = SqlAlchemyFragmentIndex(engine)
    model: LanguageModel = OllamaLanguageModel(client, settings.language_model)
    if tracer is not None:
        embeddings = TracedEmbeddingModel(embeddings, tracer)
        index = TracedFragmentIndex(index, tracer)
        model = TracedLanguageModel(model, tracer)
    search: Search = SearchNormativa(embeddings, index, glossary=load_glossary())
    if tracer is not None:
        search = TracedSearch(search, tracer)
    return AnswerQuestion(search, model)
