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
    async def execute(self, question: str) -> NotFound:
        return NotFound(NotFoundReason.NO_RELEVANT_FRAGMENT)


def client(settings: Settings) -> TestClient:
    app = create_app(
        settings,
        database_probe=FakeProbe(reachable=True),
        model_server_probe=FakeProbe(reachable=True),
        answer_question=FixedAnswerer(),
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
