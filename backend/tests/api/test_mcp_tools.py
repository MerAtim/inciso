from typing import Any

import pytest
from mcp import Client

from inciso.answering.api.mcp_tools import TOOL_NAME, build_server
from inciso.answering.application.answer_question import MAX_FRAGMENTS, MAX_QUESTION_CHARS
from inciso.answering.application.find_fragments import FRAGMENTS_NOTICE, FindFragments
from inciso.normativa.application.embedding_model import EmbeddingError
from inciso.normativa.application.search_normativa import SearchHit, StoredFragment
from tests.search_fakes import URL

pytestmark = pytest.mark.anyio

ARTICLE_9 = StoredFragment(
    1, "RG 4291/2018", "Artículo 9°", None, (), "El pedido del C.A.E. puede hacerse...", URL
)
QUESTION = "¿Cuántos días tengo para pedir el CAE?"


class FakeSearch:
    def __init__(self, similarity: float = 0.7, error: Exception | None = None) -> None:
        self._similarity = similarity
        self._error = error
        self.calls: list[tuple[str, int]] = []

    async def execute(self, question: str, limit: int) -> list[SearchHit]:
        self.calls.append((question, limit))
        if self._error is not None:
            raise self._error
        return [SearchHit(ARTICLE_9, 0.03, self._similarity)]


async def call(search: FakeSearch, arguments: dict[str, Any]) -> Any:
    async with Client(build_server(FindFragments(search))) as client:
        return await client.call_tool(TOOL_NAME, arguments)


async def test_publishes_a_single_read_only_tool() -> None:
    async with Client(build_server(FindFragments(FakeSearch()))) as client:
        tools = (await client.list_tools()).tools

    assert [tool.name for tool in tools] == [TOOL_NAME]
    tool = tools[0]
    assert tool.annotations is not None
    assert tool.annotations.read_only_hint is True
    assert tool.annotations.open_world_hint is False
    properties = tool.input_schema["properties"]
    assert properties["pregunta"]["maxLength"] == MAX_QUESTION_CHARS
    assert properties["cantidad"]["maximum"] == MAX_FRAGMENTS
    assert tool.output_schema is not None


async def test_returns_the_fragments_with_the_data_of_the_norm() -> None:
    result = await call(FakeSearch(), {"pregunta": QUESTION})

    assert not result.is_error
    assert result.structured_content == {
        "encontrado": True,
        "fragmentos": [
            {
                "norma": "RG 4291/2018",
                "articulo": "Artículo 9°",
                "anexo": None,
                "texto": "El pedido del C.A.E. puede hacerse...",
                "enlace": URL,
            }
        ],
        "aviso": FRAGMENTS_NOTICE,
    }


async def test_says_not_found_below_the_threshold() -> None:
    result = await call(FakeSearch(similarity=0.3), {"pregunta": QUESTION})

    assert result.structured_content["encontrado"] is False
    assert result.structured_content["fragmentos"] == []


async def test_passes_the_count() -> None:
    search = FakeSearch()

    await call(search, {"pregunta": QUESTION, "cantidad": 2})

    assert search.calls == [(QUESTION, 2)]


@pytest.mark.parametrize(
    "arguments",
    [
        {"pregunta": ""},
        {"pregunta": "   "},
        {"pregunta": "x" * (MAX_QUESTION_CHARS + 1)},
        {"pregunta": QUESTION, "cantidad": MAX_FRAGMENTS + 1},
        {"pregunta": QUESTION, "cantidad": 0},
    ],
)
async def test_rejects_invalid_arguments_before_searching(arguments: dict[str, Any]) -> None:
    search = FakeSearch()

    result = await call(search, arguments)

    assert result.is_error
    assert search.calls == []


async def test_without_the_model_server_it_says_so() -> None:
    result = await call(FakeSearch(error=EmbeddingError("ConnectError")), {"pregunta": QUESTION})

    assert result.is_error
    assert "El servidor de modelos no está disponible" in result.content[0].text
