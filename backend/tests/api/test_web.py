"""La página y sus cabeceras de seguridad, sin navegador (ADR-0015)."""

import re

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from inciso.answering.application.answer_question import NOTICE, NotFound, NotFoundReason
from inciso.config import Settings
from inciso.main import create_app
from inciso.web import CONTENT_SECURITY_POLICY, STATIC_DIR
from tests.fakes import FakeProbe


class FixedAnswerer:
    def __init__(self) -> None:
        self.questions: list[str] = []

    async def execute(self, question: str) -> NotFound:
        self.questions.append(question)
        return NotFound(NotFoundReason.NO_RELEVANT_FRAGMENT)


def client(settings: Settings, answerer: FixedAnswerer | None = None) -> TestClient:
    app = create_app(
        settings,
        database_probe=FakeProbe(reachable=True),
        model_server_probe=FakeProbe(reachable=True),
        answer_question=answerer or FixedAnswerer(),
    )
    return TestClient(app)


@pytest.mark.parametrize(
    ("path", "content_type"),
    [
        ("/", "text/html"),
        ("/static/app.js", "text/javascript"),
        ("/static/styles.css", "text/css"),
    ],
)
def test_serves_the_page_with_its_security_headers(
    settings: Settings, path: str, content_type: str
) -> None:
    with client(settings) as c:
        response = c.get(path)

    assert response.status_code == status.HTTP_200_OK
    assert response.headers["content-type"].startswith(content_type)
    assert response.headers["content-security-policy"] == CONTENT_SECURITY_POLICY
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"


def test_the_page_answers_head_requests(settings: Settings) -> None:
    with client(settings) as c:
        response = c.head("/")

    assert response.status_code == status.HTTP_200_OK
    assert response.headers["content-security-policy"] == CONTENT_SECURITY_POLICY


def test_the_api_answers_carry_the_headers_too(settings: Settings) -> None:
    with client(settings) as c:
        response = c.post("/api/consultas", json={"question": "¿Hay que facturar?"})

    assert response.json()["notice"] == NOTICE
    assert response.headers["content-security-policy"] == CONTENT_SECURITY_POLICY
    assert response.headers["x-content-type-options"] == "nosniff"


def test_the_interactive_docs_stay_outside_the_policy(settings: Settings) -> None:
    """Swagger carga sus archivos de otro dominio: con la CSP no se vería."""
    with client(settings) as c:
        response = c.get("/api/docs")

    assert response.status_code == status.HTTP_200_OK
    assert "content-security-policy" not in response.headers
    assert response.headers["x-content-type-options"] == "nosniff"


def test_the_page_does_not_appear_in_the_api_contract(settings: Settings) -> None:
    with client(settings) as c:
        paths = c.get("/api/openapi.json").json()["paths"]

    assert "/" not in paths


def test_the_page_uses_no_inline_code_nor_html_from_strings() -> None:
    """Las dos defensas del ADR-0015 se pueden romper con una línea: este test lo avisa."""
    script = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    page = (STATIC_DIR / "index.html").read_text(encoding="utf-8")

    for forbidden in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert forbidden not in script
    assert "<script>" not in page
    assert "<style" not in page
    assert re.search(r"\son[a-z]+=", page) is None


@pytest.mark.parametrize(
    "content_type",
    [
        "text/plain",
        "application/x-www-form-urlencoded",
        "multipart/form-data; boundary=x",
        None,
    ],
)
def test_the_endpoint_takes_only_json(settings: Settings, content_type: str | None) -> None:
    """CSRF: un formulario de otro sitio puede mandar estos tipos sin permiso del navegador;
    JSON, no, porque pide CORS, que no está habilitado. Ninguno de estos llega a consultar."""
    answerer = FixedAnswerer()
    headers = {"Content-Type": content_type} if content_type else {}

    with client(settings, answerer) as c:
        response = c.post("/api/consultas", content='{"question": "hola"}', headers=headers)

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert answerer.questions == []


def test_no_other_site_is_allowed_to_call_the_api(settings: Settings) -> None:
    """Sin CORS, el navegador no deja que una página de otro dominio lea ni mande JSON."""
    with client(settings) as c:
        response = c.options(
            "/api/consultas",
            headers={
                "Origin": "https://otro.example",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )

    assert "access-control-allow-origin" not in response.headers
