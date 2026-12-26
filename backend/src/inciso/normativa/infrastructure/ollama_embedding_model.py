"""Adaptador del puerto EmbeddingModel para Ollama (ADR-0002: modelos locales)."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import batched

import httpx2

from inciso.normativa.application.embedding_model import EmbeddingError
from inciso.normativa.domain.embedding import Embedding

EMBED_PATH = "/api/embed"
DEFAULT_BATCH_SIZE = 16
# En CPU, la primera llamada incluye cargar el modelo en memoria.
DEFAULT_TIMEOUT_SECONDS = 300.0
_MAX_ERROR_CHARS = 200


@dataclass(frozen=True, slots=True)
class Prefixes:
    """Lo que el modelo espera delante de cada texto, por ejemplo "search_query: "."""

    document: str = ""
    query: str = ""


# Los prefijos que recomienda la ficha de cada modelo (consultadas el 2026-12-26). bge-m3 no
# usa; Qwen3 recomienda la instrucción en inglés aun para textos en otros idiomas.
KNOWN_PREFIXES = {
    "bge-m3": Prefixes(),
    "embeddinggemma": Prefixes(
        document="title: none | text: ", query="task: search result | query: "
    ),
    "qwen3-embedding": Prefixes(
        query=(
            "Instruct: Given a web search query, retrieve relevant passages that answer"
            " the query\nQuery:"
        )
    ),
}


def prefixes_for(model: str) -> Prefixes:
    """Prefijos de un modelo de Ollama, con o sin etiqueta: "qwen3-embedding:0.6b"."""
    name = model.split(":", 1)[0]
    if name not in KNOWN_PREFIXES:
        msg = f"No se conocen los prefijos de {model}: hay que sumarlos a KNOWN_PREFIXES"
        raise ValueError(msg)
    return KNOWN_PREFIXES[name]


class OllamaEmbeddingModel:
    def __init__(
        self,
        client: httpx2.AsyncClient,
        model: str,
        *,
        prefixes: Prefixes = Prefixes(),
        batch_size: int = DEFAULT_BATCH_SIZE,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        if batch_size < 1:
            msg = "El tamaño del lote tiene que ser al menos 1"
            raise ValueError(msg)
        self._client = client
        self._model = model
        self._prefixes = prefixes
        self._batch_size = batch_size
        self._timeout_seconds = timeout_seconds

    @property
    def name(self) -> str:
        return self._model

    async def embed_documents(self, texts: Sequence[str]) -> list[Embedding]:
        embeddings: list[Embedding] = []
        for batch in batched(texts, self._batch_size, strict=False):
            embeddings.extend(await self._embed([self._prefixes.document + t for t in batch]))
        if len({embedding.dimensions for embedding in embeddings}) > 1:
            msg = f"{self._model} devolvió vectores de dimensiones distintas"
            raise EmbeddingError(msg)
        return embeddings

    async def embed_query(self, text: str) -> Embedding:
        [embedding] = await self._embed([self._prefixes.query + text])
        return embedding

    async def _embed(self, inputs: list[str]) -> list[Embedding]:
        # Sin recorte: por defecto Ollama corta en silencio el texto que excede el contexto
        # del modelo, y un artículo largo quedaría buscable solo en parte.
        payload = {"model": self._model, "input": inputs, "truncate": False}
        try:
            async with asyncio.timeout(self._timeout_seconds):
                # El plazo va en cada pedido: el del cliente suele ser de pocos segundos,
                # y un lote de artículos largos en CPU tarda más.
                response = await self._client.post(
                    EMBED_PATH, json=payload, timeout=self._timeout_seconds
                )
        except (httpx2.HTTPError, TimeoutError) as exc:
            cause = type(exc).__name__
            msg = f"Ollama no respondió al pedir vectores con {self._model} ({cause})"
            raise EmbeddingError(msg) from exc
        if response.is_error:
            msg = f"Ollama rechazó el pedido de vectores con {self._model}: {_error_of(response)}"
            raise EmbeddingError(msg)
        return self._parse(response, expected=len(inputs))

    def _parse(self, response: httpx2.Response, *, expected: int) -> list[Embedding]:
        try:
            body = response.json()
        except ValueError:
            body = None
        vectors = body.get("embeddings") if isinstance(body, dict) else None
        if not isinstance(vectors, list) or len(vectors) != expected:
            msg = f"La respuesta de Ollama no trae un vector por texto ({expected} pedidos)"
            raise EmbeddingError(msg)
        try:
            return [Embedding(self._model, _numbers(vector)) for vector in vectors]
        except ValueError as exc:
            msg = f"Ollama devolvió un vector inválido con {self._model}: {exc}"
            raise EmbeddingError(msg) from exc


def _numbers(vector: object) -> tuple[float, ...]:
    # bool es subclase de int en Python: true no es un componente válido.
    if not isinstance(vector, list) or not all(
        isinstance(value, int | float) and not isinstance(value, bool) for value in vector
    ):
        msg = "el vector no es una lista de números"
        raise ValueError(msg)
    return tuple(float(value) for value in vector)


def _error_of(response: httpx2.Response) -> str:
    """El motivo que da Ollama, por ejemplo que el modelo no está descargado."""
    try:
        body = response.json()
    except ValueError:
        body = None
    error = body.get("error") if isinstance(body, dict) else None
    reason = error if isinstance(error, str) else f"HTTP {response.status_code}"
    return reason[:_MAX_ERROR_CHARS]
