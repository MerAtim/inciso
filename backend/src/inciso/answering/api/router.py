"""Endpoint de consultas: una pregunta entra, sale una respuesta con fuentes o "no encontré".

El router solo traduce entre HTTP y el caso de uso: la decisión de qué se muestra vive en
AnswerQuestion (ADR-0010).
"""

from typing import Annotated, Protocol

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field, StringConstraints

from inciso.answering.api.limits import QueryLimits
from inciso.answering.application.answer_question import (
    MAX_QUESTION_CHARS,
    Answer,
    NotFound,
    NotFoundReason,
    QuestionError,
)
from inciso.normativa.application.embedding_model import EmbeddingError

router = APIRouter(prefix="/consultas", tags=["consultas"])

# Lo que tarda más o menos una consulta en CPU: cuándo conviene volver a probar si el tope de
# consultas simultáneas está lleno.
BUSY_RETRY_AFTER_SECONDS = 60
# Si el servidor no sabe quién pregunta (no debería pasar con uvicorn), todos esos pedidos
# comparten un mismo límite: es más seguro que no limitarlos.
UNKNOWN_CLIENT = "desconocido"


class Answerer(Protocol):
    async def execute(self, question: str) -> Answer | NotFound: ...


class QueryRequest(BaseModel):
    question: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_CHARS),
    ] = Field(description="La pregunta, en español.")


class SourceResponse(BaseModel):
    """Una fuente, armada con los datos guardados de la norma: no la escribe el modelo."""

    norm: str = Field(examples=["RG 4291/2018"])
    provision: str = Field(examples=["Artículo 9°"])
    annex: str | None
    quote: str = Field(description="El texto citado, tal como está en la norma.")
    url: str = Field(description="La norma completa en argentina.gob.ar.")


class QueryResponse(BaseModel):
    found: bool
    answer: str | None = Field(description="Texto plano; null si no se encontró.")
    sources: list[SourceResponse]
    reason: NotFoundReason | None = Field(description='Por qué se respondió "no encontré".')
    notice: str = Field(description="Aviso de que la respuesta es orientativa.")


def get_answer_question(request: Request) -> Answerer:
    use_case: Answerer = request.app.state.answer_question
    return use_case


def get_query_limits(request: Request) -> QueryLimits:
    limits: QueryLimits = request.app.state.query_limits
    return limits


def client_of(request: Request) -> str:
    """La IP del cliente. Detrás de un proxy, uvicorn la toma de X-Forwarded-For solo si el
    proxy está en forwarded_allow_ips; si no, todos compartirían la IP del proxy."""
    return request.client.host if request.client else UNKNOWN_CLIENT


@router.post(
    "",
    summary="Responde una pregunta sobre la normativa, con citas verificadas",
    description=(
        "Busca en la normativa vigente y responde solo si cada cita se verifica contra el "
        'texto guardado; si no, devuelve "no encontré" con el motivo. En CPU, una respuesta '
        "tarda alrededor de un minuto."
    ),
    responses={
        status.HTTP_429_TOO_MANY_REQUESTS: {
            "description": "Este cliente pasó el límite de consultas; Retry-After dice cuándo "
            "volver a probar",
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "description": "Ya hay demasiadas consultas en curso, o el servidor de modelos no "
            "está disponible",
        },
    },
)
async def ask(
    body: QueryRequest,
    request: Request,
    answer_question: Annotated[Answerer, Depends(get_answer_question)],
    limits: Annotated[QueryLimits, Depends(get_query_limits)],
) -> QueryResponse:
    retry_after = limits.rate.acquire(client_of(request))
    if retry_after is not None:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Demasiadas consultas seguidas",
            headers={"Retry-After": str(retry_after)},
        )
    if not limits.concurrency.try_acquire():
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Hay demasiadas consultas en curso",
            headers={"Retry-After": str(BUSY_RETRY_AFTER_SECONDS)},
        )
    try:
        result = await answer_question.execute(body.question)
    except QuestionError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except EmbeddingError as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "El servidor de modelos no está disponible"
        ) from exc
    finally:
        limits.concurrency.release()
    if isinstance(result, NotFound):
        return QueryResponse(
            found=False, answer=None, sources=[], reason=result.reason, notice=result.notice
        )
    sources = [
        SourceResponse(norm=s.norm, provision=s.provision, annex=s.annex, quote=s.quote, url=s.url)
        for s in result.sources
    ]
    return QueryResponse(
        found=True, answer=result.text, sources=sources, reason=None, notice=result.notice
    )
