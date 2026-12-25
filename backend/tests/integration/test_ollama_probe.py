import os

import httpx2
import pytest

from inciso.health.infrastructure.ollama_probe import OllamaProbe

pytestmark = pytest.mark.anyio


@pytest.fixture
def ollama_url() -> str:
    # La CI no tiene Ollama (ADR-0005: allí se usan vectores precalculados), así que este
    # test corre solo en local, cuando se define la variable a propósito.
    url = os.environ.get("INCISO_OLLAMA_URL")
    if url is None:
        pytest.skip("INCISO_OLLAMA_URL no está definida: se omite el test contra Ollama")
    return url


@pytest.mark.integration
async def test_reachable_with_real_ollama(ollama_url: str) -> None:
    async with httpx2.AsyncClient(base_url=ollama_url) as client:
        assert await OllamaProbe(client).is_reachable()
