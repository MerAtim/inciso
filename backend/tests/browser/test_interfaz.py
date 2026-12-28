"""La interfaz en un navegador real (ADR-0015): lo que trae la API se ve como texto."""

import json

from playwright.sync_api import Page, Route, expect

from inciso.answering.application.answer_question import (
    NOTICE,
    Answer,
    NotFound,
    NotFoundReason,
    Source,
)
from tests.browser.conftest import LiveApp
from tests.search_fakes import URL

ARTICLE_9 = Source(
    "RG 4291/2018",
    "Artículo 9°",
    None,
    "El pedido del C.A.E. puede hacerse dentro de los CINCO (5) días corridos.",
    URL,
)
INJECTED = "<img src=x onerror=\"document.title='ejecutado'\">"


def ask(page: Page, question: str = "¿Cuántos días tengo para pedir el CAE?") -> None:
    page.get_by_label("Tu pregunta").fill(question)
    page.get_by_role("button", name="Preguntar").click()


def answer_with(page: Page, status: int, headers: dict[str, str] | None = None) -> None:
    """Responde el endpoint con un estado armado, sin pasar por la aplicación."""

    def handle(route: Route) -> None:
        route.fulfill(
            status=status,
            headers=headers or {},
            content_type="application/json",
            body=json.dumps({"detail": "x"}),
        )

    page.route("**/api/consultas", handle)


def test_shows_the_answer_with_its_sources_and_the_notice(page: Page, live_app: LiveApp) -> None:
    live_app.answerer.result = Answer("Cinco días corridos.", (ARTICLE_9,))

    ask(page, "  ¿Cuántos días tengo para pedir el CAE?  ")

    result = page.locator("#resultado")
    expect(result.get_by_role("heading", name="Respuesta")).to_be_visible()
    expect(result).to_contain_text("Cinco días corridos.")
    expect(result.locator("blockquote")).to_have_text(ARTICLE_9.quote)
    expect(page.locator("#aviso")).to_have_text(NOTICE)
    link = result.get_by_role("link", name="RG 4291/2018, Artículo 9°")
    expect(link).to_have_attribute("href", URL)
    expect(link).to_have_attribute("rel", "noopener noreferrer")
    expect(link).to_have_attribute("target", "_blank")
    assert live_app.answerer.questions == ["¿Cuántos días tengo para pedir el CAE?"]


def test_html_in_the_answer_is_shown_as_text(page: Page, live_app: LiveApp) -> None:
    """LLM10: un texto con código escondido se ve tal cual y no se ejecuta."""
    source = Source(f"RG {INJECTED}", "Artículo 1°", INJECTED, f"<b>{INJECTED}</b>", URL)
    live_app.answerer.result = Answer(f"Respuesta {INJECTED}", (source,))
    title = page.title()

    ask(page)

    result = page.locator("#resultado")
    expect(result.locator(".respuesta")).to_have_text(f"Respuesta {INJECTED}")
    expect(result.locator("blockquote")).to_have_text(f"<b>{INJECTED}</b>")
    expect(result.get_by_role("link")).to_contain_text(INJECTED)
    assert result.locator("img, b").count() == 0
    assert page.title() == title


def test_the_policy_blocks_inline_code_even_if_html_gets_in(page: Page) -> None:
    """La segunda capa: si algo entrara como HTML, la CSP no deja correr su código."""
    title = page.evaluate(
        """(html) => new Promise((resolve) => {
            document.body.insertAdjacentHTML("beforeend", html);
            document.body.lastElementChild.addEventListener(
                "error", () => setTimeout(() => resolve(document.title), 100));
        })""",
        INJECTED,
    )

    assert title != "ejecutado"


def test_a_source_outside_the_official_site_has_no_link(page: Page, live_app: LiveApp) -> None:
    sources = (
        Source("RG 1", "Artículo 1°", None, "Uno.", "javascript:alert(1)"),
        Source("RG 2", "Artículo 2°", None, "Dos.", "https://www.argentina.gob.ar.example.com/"),
    )
    live_app.answerer.result = Answer("Respuesta.", sources)

    ask(page)

    result = page.locator("#resultado")
    expect(result).to_contain_text("RG 2, Artículo 2°")
    assert result.get_by_role("link").count() == 0


def test_not_found_explains_why_without_the_reason_code(page: Page, live_app: LiveApp) -> None:
    live_app.answerer.result = NotFound(NotFoundReason.UNVERIFIED_CITATION)

    ask(page)

    result = page.locator("#resultado")
    expect(result.get_by_role("heading", name="No encontré la respuesta")).to_be_visible()
    expect(result).to_contain_text("no está en la norma")
    expect(page.locator("#aviso")).to_have_text(NOTICE)
    expect(result).not_to_contain_text(NotFoundReason.UNVERIFIED_CITATION.value)


def test_waits_with_the_button_disabled(page: Page) -> None:
    pending: list[Route] = []
    page.route("**/api/consultas", pending.append)

    ask(page)

    expect(page.get_by_role("button", name="Preguntar")).to_be_disabled()
    expect(page.locator("#resultado")).to_contain_text("Puede tardar cerca de un minuto")
    pending[0].fulfill(
        content_type="application/json",
        body=json.dumps(
            {"found": False, "answer": None, "sources": [], "reason": None, "notice": "Otro."}
        ),
    )
    expect(page.get_by_role("button", name="Preguntar")).to_be_enabled()
    expect(page.locator("#resultado")).to_contain_text("No encontré")
    expect(page.locator("#aviso")).to_have_text("Otro.")


def test_the_notice_is_visible_before_asking(page: Page) -> None:
    expect(page.locator("#aviso")).to_have_text(NOTICE)


def test_too_many_queries_says_when_to_try_again(page: Page) -> None:
    answer_with(page, 429, {"Retry-After": "540"})

    ask(page)

    expect(page.locator("#resultado")).to_have_text(
        "Hiciste muchas preguntas seguidas. Probá de nuevo en 9 minutos."
    )


def test_busy_server_asks_to_wait_a_minute(page: Page) -> None:
    answer_with(page, 503, {"Retry-After": "60"})

    ask(page)

    expect(page.locator("#resultado")).to_contain_text("Hay otra consulta en curso")


def test_missing_models_say_so(page: Page) -> None:
    answer_with(page, 503)

    ask(page)

    expect(page.locator("#resultado")).to_contain_text("servidor de modelos no está disponible")


def test_server_error_shows_a_generic_message(page: Page) -> None:
    answer_with(page, 500)

    ask(page)

    expect(page.locator("#resultado")).to_contain_text("Algo falló del lado del servidor")


def test_unreachable_server_says_so(page: Page) -> None:
    page.route("**/api/consultas", lambda route: route.abort())

    ask(page)

    expect(page.locator("#resultado")).to_contain_text("No pude conectarme con el servidor")


def test_an_empty_question_is_not_sent(page: Page, live_app: LiveApp) -> None:
    ask(page, "   ")

    expect(page.locator("#resultado")).to_have_text("Escribí una pregunta.")
    expect(page.get_by_label("Tu pregunta")).to_be_focused()
    assert live_app.answerer.questions == []


def test_works_with_the_keyboard_only(page: Page, live_app: LiveApp) -> None:
    live_app.answerer.result = Answer("Cinco días corridos.", (ARTICLE_9,))

    page.keyboard.press("Tab")
    expect(page.get_by_label("Tu pregunta")).to_be_focused()
    page.keyboard.type("¿Cuántos días tengo para pedir el CAE?")
    page.keyboard.press("Tab")
    expect(page.get_by_role("button", name="Preguntar")).to_be_focused()
    page.keyboard.press("Enter")

    expect(page.locator("#resultado")).to_contain_text("Cinco días corridos.")
    expect(page.locator("#resultado")).to_have_attribute("aria-live", "polite")


def test_another_page_cannot_frame_it(page: Page, live_app: LiveApp) -> None:
    """Clickjacking: con frame-ancestors 'none', el navegador no carga la página en un marco."""
    other = page.context.new_page()
    other.set_content(f'<iframe src="{live_app.url}/"></iframe>')
    frame = other.frames[1]
    frame.wait_for_load_state()

    assert frame.locator("#consulta").count() == 0
    assert frame.url != f"{live_app.url}/"
