"""Un navegador real contra la aplicación levantada con un caso de uso falso (ADR-0015).

Sin el navegador de Playwright instalado, los tests se saltean en local; en la CI fallan, para
que no pasen sin correr.

El navegador vive lo que dura cada archivo de tests: la API sincrónica de Playwright deja un
bucle de asyncio andando, y los tests asíncronos que vienen después no podrían correr.
"""

import os
import socket
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, field

import pytest
import uvicorn
from playwright.sync_api import Browser, Page, sync_playwright
from playwright.sync_api import Error as PlaywrightError
from pydantic import SecretStr

from inciso.answering.application.answer_question import (
    Answer,
    NotFound,
    NotFoundReason,
)
from inciso.config import Settings
from inciso.main import create_app
from tests.fakes import FakeProbe

INSTALL_HINT = "uv run playwright install chromium --only-shell"
STARTUP_SECONDS = 10
NOT_FOUND = NotFound(NotFoundReason.NO_RELEVANT_FRAGMENT)


@dataclass
class ScriptedAnswerer:
    """Devuelve lo que el test le indica y anota las preguntas que llegan."""

    result: Answer | NotFound = NOT_FOUND
    questions: list[str] = field(default_factory=list)

    async def execute(self, question: str) -> Answer | NotFound:
        self.questions.append(question)
        return self.result


@dataclass(frozen=True)
class LiveApp:
    url: str
    answerer: ScriptedAnswerer


@pytest.fixture(scope="module")
def browser() -> Iterator[Browser]:
    with sync_playwright() as playwright:
        try:
            launched = playwright.chromium.launch()
        except PlaywrightError as exc:
            if os.environ.get("CI"):
                raise
            pytest.skip(f"Falta el navegador de Playwright ({INSTALL_HINT}): {exc}")
        yield launched
        launched.close()


@pytest.fixture(scope="module")
def live_app(settings_for_browser: Settings) -> Iterator[LiveApp]:
    answerer = ScriptedAnswerer()
    app = create_app(
        settings_for_browser,
        database_probe=FakeProbe(reachable=True),
        model_server_probe=FakeProbe(reachable=True),
        answer_question=answerer,
    )
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + STARTUP_SECONDS
    while not server.started:
        if not thread.is_alive() or time.monotonic() > deadline:
            pytest.fail("La aplicación no arrancó para los tests del navegador")
        thread.join(0.05)
    yield LiveApp(f"http://127.0.0.1:{port}", answerer)
    server.should_exit = True
    thread.join(5)
    sock.close()


@pytest.fixture(scope="module")
def settings_for_browser() -> Settings:
    """Los tests hacen muchas consultas seguidas desde la misma IP: el límite por cliente se
    sube para que no corte. El 429 se prueba con una respuesta armada."""
    return Settings(
        environment="test",
        database_url=SecretStr("postgresql+psycopg://test:test@localhost:5432/test"),
        rate_limit_requests=10_000,
    )


@pytest.fixture
def page(browser: Browser, live_app: LiveApp) -> Iterator[Page]:
    live_app.answerer.result = NOT_FOUND
    live_app.answerer.questions.clear()
    context = browser.new_context(locale="es-AR")
    opened = context.new_page()
    opened.goto(live_app.url)
    yield opened
    context.close()
