import httpx2
import pytest

from inciso.health.infrastructure.ollama_probe import OllamaProbe

pytestmark = pytest.mark.anyio


@pytest.mark.integration
async def test_reachable_with_real_ollama(ollama_url: str) -> None:
    async with httpx2.AsyncClient(base_url=ollama_url) as client:
        assert await OllamaProbe(client).is_reachable()
