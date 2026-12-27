"""Adaptador del puerto LanguageModel para Ollama (ADR-0002: modelos locales)."""

import asyncio
from collections.abc import Mapping

import httpx2

from inciso.answering.application.language_model import LanguageModelError
from inciso.normativa.infrastructure.ollama_embedding_model import error_of

CHAT_PATH = "/api/chat"
# En CPU, la primera llamada incluye cargar el modelo en memoria (ADR-0010: tiempo máximo).
DEFAULT_TIMEOUT_SECONDS = 300.0
# Tope del largo de la respuesta (ADR-0010). Una respuesta breve con dos o tres citas entra
# con margen; si se corta, el JSON queda incompleto y la respuesta es "no encontré".
DEFAULT_MAX_OUTPUT_TOKENS = 768
# Contexto del modelo: instrucciones, hasta 5 fragmentos de 2000 caracteres y la pregunta.
DEFAULT_CONTEXT_TOKENS = 8192


class OllamaLanguageModel:
    def __init__(
        self,
        client: httpx2.AsyncClient,
        model: str,
        *,
        max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS,
        context_tokens: int = DEFAULT_CONTEXT_TOKENS,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        self._client = client
        self._model = model
        self._max_output_tokens = max_output_tokens
        self._context_tokens = context_tokens
        self._timeout_seconds = timeout_seconds

    @property
    def name(self) -> str:
        return self._model

    async def complete(self, system: str, user: str, *, schema: Mapping[str, object]) -> str:
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "format": dict(schema),
            "stream": False,
            # Sin razonamiento previo: en CPU multiplica el tiempo, y la respuesta se apoya en
            # citar, no en deducir.
            "think": False,
            # Temperatura 0: la misma pregunta con los mismos fragmentos da la misma respuesta.
            "options": {
                "temperature": 0,
                "num_predict": self._max_output_tokens,
                "num_ctx": self._context_tokens,
            },
        }
        try:
            async with asyncio.timeout(self._timeout_seconds):
                response = await self._client.post(
                    CHAT_PATH, json=payload, timeout=self._timeout_seconds
                )
        except (httpx2.HTTPError, TimeoutError) as exc:
            cause = type(exc).__name__
            msg = f"Ollama no respondió al pedir una respuesta a {self._model} ({cause})"
            raise LanguageModelError(msg) from exc
        if response.is_error:
            msg = f"Ollama rechazó el pedido a {self._model}: {error_of(response)}"
            raise LanguageModelError(msg)
        return self._content(response)

    def _content(self, response: httpx2.Response) -> str:
        try:
            body = response.json()
        except ValueError:
            body = None
        message = body.get("message") if isinstance(body, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            msg = f"La respuesta de Ollama no trae el texto de {self._model}"
            raise LanguageModelError(msg)
        return content
