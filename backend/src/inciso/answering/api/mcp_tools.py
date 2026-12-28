"""Servidor MCP con una sola herramienta de lectura, buscar_normativa (ADR-0014).

Como el router del endpoint, solo traduce entre el protocolo y el caso de uso: la decisión de
qué fragmentos se devuelven vive en FindFragments.
"""

from typing import Annotated, Protocol

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from inciso.answering.application.answer_question import (
    MAX_FRAGMENTS,
    MAX_QUESTION_CHARS,
    QuestionError,
)
from inciso.answering.application.find_fragments import FRAGMENTS_NOTICE
from inciso.normativa.application.embedding_model import EmbeddingError
from inciso.normativa.application.search_normativa import StoredFragment

TOOL_NAME = "buscar_normativa"

INSTRUCTIONS = (
    "Inciso busca en la normativa argentina vigente de facturación electrónica. Usá "
    f"{TOOL_NAME} para cualquier pregunta sobre ese tema y respondé solo con lo que devuelve."
)

TOOL_DESCRIPTION = (
    "Busca en la normativa argentina vigente de facturación electrónica los fragmentos que "
    "responden una pregunta. Devuelve cada fragmento con su norma, artículo, texto completo y "
    "enlace a argentina.gob.ar. Al responder, citá el texto tal cual y dá el enlace. Si "
    "encontrado es false, decí que no está en la normativa cargada: no respondas de memoria."
)


class Finder(Protocol):
    async def execute(self, question: str, count: int) -> list[StoredFragment]: ...


class FragmentOutput(BaseModel):
    """Un fragmento, con los datos guardados de la norma."""

    norma: str = Field(examples=["RG 4291/2018"])
    articulo: str = Field(examples=["Artículo 9°"])
    anexo: str | None
    texto: str = Field(description="El texto completo del fragmento, tal como está guardado.")
    enlace: str = Field(description="La norma completa en argentina.gob.ar.")


class SearchOutput(BaseModel):
    encontrado: bool = Field(description="false si ningún fragmento se parece a la pregunta.")
    fragmentos: list[FragmentOutput]
    aviso: str


def build_server(finder: Finder) -> MCPServer:
    server = MCPServer("inciso", instructions=INSTRUCTIONS)

    @server.tool(
        name=TOOL_NAME,
        description=TOOL_DESCRIPTION,
        annotations=ToolAnnotations(
            title="Buscar en la normativa",
            read_only_hint=True,
            idempotent_hint=True,
            open_world_hint=False,
        ),
    )
    async def search(
        pregunta: Annotated[
            str,
            Field(min_length=1, max_length=MAX_QUESTION_CHARS, description="La pregunta."),
        ],
        cantidad: Annotated[
            int,
            Field(ge=1, le=MAX_FRAGMENTS, description="Cuántos fragmentos devolver."),
        ] = MAX_FRAGMENTS,
    ) -> SearchOutput:
        try:
            fragments = await finder.execute(pregunta, cantidad)
        except QuestionError as exc:
            raise ToolError(str(exc)) from exc
        except EmbeddingError as exc:
            msg = "El servidor de modelos no está disponible"
            raise ToolError(msg) from exc
        return SearchOutput(
            encontrado=bool(fragments),
            fragmentos=[_output(fragment) for fragment in fragments],
            aviso=FRAGMENTS_NOTICE,
        )

    return server


def _output(fragment: StoredFragment) -> FragmentOutput:
    return FragmentOutput(
        norma=fragment.norm,
        articulo=fragment.provision,
        anexo=fragment.annex,
        texto=fragment.text,
        enlace=fragment.source_url,
    )
