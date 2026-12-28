"""Interfaz web (ADR-0015): una página estática servida en el mismo origen que la API."""

from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

STATIC_DIR = Path(__file__).parent / "static"

# Sin scripts ni estilos en línea, y nada de otro dominio: aunque un texto del modelo se
# colara como HTML, el navegador no ejecutaría lo que trae.
CONTENT_SECURITY_POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
    "connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
)
SECURITY_HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}

type CallNext = Callable[[Request], Awaitable[Response]]


def add_web(app: FastAPI, *, docs_url: str | None) -> None:
    """Suma la página en `/`, sus archivos en `/static` y las cabeceras de seguridad en
    todas las respuestas. La documentación interactiva carga archivos de otro dominio y queda
    fuera de la CSP."""

    @app.middleware("http")
    async def security_headers(request: Request, call_next: CallNext) -> Response:
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            if name == "Content-Security-Policy" and _is_docs(request.url.path, docs_url):
                continue
            response.headers.setdefault(name, value)
        return response

    @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def _is_docs(path: str, docs_url: str | None) -> bool:
    return docs_url is not None and path.startswith(docs_url)
