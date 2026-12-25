"""Raíz de composición: arma la aplicación y conecta cada puerto con su adaptador."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import version

import httpx2
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from inciso.config import Settings, get_settings
from inciso.health.api.router import router as health_router
from inciso.health.application.check_readiness import (
    CheckReadiness,
    DatabaseProbe,
    ModelServerProbe,
)
from inciso.health.infrastructure.database_probe import SqlAlchemyDatabaseProbe
from inciso.health.infrastructure.ollama_probe import OllamaProbe

API_PREFIX = "/api"


def create_app(
    settings: Settings | None = None,
    *,
    database_probe: DatabaseProbe | None = None,
    model_server_probe: ModelServerProbe | None = None,
) -> FastAPI:
    """Crea la aplicación. Los `*_probe` permiten reemplazar las dependencias en tests."""
    settings = settings or get_settings()

    engine: AsyncEngine | None = None
    if database_probe is None:
        engine = create_async_engine(settings.database_url.get_secret_value(), pool_pre_ping=True)
        database_probe = SqlAlchemyDatabaseProbe(engine)

    ollama_client: httpx2.AsyncClient | None = None
    if model_server_probe is None:
        # Timeout también en el cliente, no solo en la sonda: ninguna llamada a Ollama
        # queda colgada aunque se use sin pasar por asyncio.timeout.
        ollama_client = httpx2.AsyncClient(base_url=str(settings.ollama_url), timeout=5.0)
        model_server_probe = OllamaProbe(ollama_client)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        if engine is not None:
            await engine.dispose()
        if ollama_client is not None:
            await ollama_client.aclose()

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
    app.include_router(health_router, prefix=API_PREFIX)
    return app
