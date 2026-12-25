"""Adaptador: verifica Ollama con el endpoint más barato de su API, el de versión."""

import asyncio
import logging

import httpx2

logger = logging.getLogger(__name__)

VERSION_PATH = "/api/version"


class OllamaProbe:
    def __init__(self, client: httpx2.AsyncClient, *, timeout_seconds: float = 2.0) -> None:
        self._client = client
        self._timeout_seconds = timeout_seconds

    async def is_reachable(self) -> bool:
        try:
            async with asyncio.timeout(self._timeout_seconds):
                response = await self._client.get(VERSION_PATH)
            response.raise_for_status()
            body = response.json()
        except httpx2.HTTPError, ValueError, TimeoutError:
            logger.warning("Ollama no responde", exc_info=True)
            return False
        # La respuesta se valida como cualquier dato externo: un servicio cualquiera
        # escuchando en ese puerto no cuenta como Ollama.
        if not isinstance(body, dict) or not isinstance(body.get("version"), str):
            logger.warning("La respuesta de %s no tiene el formato de Ollama", VERSION_PATH)
            return False
        return True
