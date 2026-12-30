import pytest

from inciso.normativa.domain.query import search_text


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        (
            "Soy Juana Pérez, ¿puedo hacer facturas desde el celular?",
            "¿Puedo hacer facturas desde el celular?",
        ),
        (
            "Buen día, soy Martín Rodríguez. ¿Cuántos días tengo para pedir el CAE?",
            "¿Cuántos días tengo para pedir el CAE?",
        ),
        (
            "Hola, mi nombre es Ana López y mi CUIT es 27-30123456-4. ¿Cómo verifico un CAE?",
            "¿Cómo verifico un CAE?",
        ),
        (
            "Me llamo Pedro Sánchez. Si me dieron el CAE, ¿reconocen la venta?",
            "Si me dieron el CAE, ¿reconocen la venta?",
        ),
        (
            "Buenas tardes, soy María José Fernández (CUIL 27-28999888-1). Se cayó el sistema.",
            "Se cayó el sistema.",
        ),
        ("Hola, ¿cómo va? ¿Puedo facturar desde el celular?", "¿Puedo facturar desde el celular?"),
        (
            "Soy Juan Pérez, CUIT 20-12345678-9, ¿cuánto se paga de monotributo?",
            "¿Cuánto se paga de monotributo?",
        ),
        (
            "Soy Ana de la Fuente y tengo un kiosco. ¿Qué factura hago?",
            "Tengo un kiosco. ¿Qué factura hago?",
        ),
        ("¿Qué factura hago? Mi DNI es 30.123.456", "¿Qué factura hago?"),
        ("¿Qué factura le hago al 20-12345678-9?", "¿Qué factura le hago al?"),
        ("Hola! ¿Qué es el CAE?", "¿Qué es el CAE?"),
    ],
)
def test_removes_greetings_names_and_ids(question: str, expected: str) -> None:
    assert search_text(question) == expected


@pytest.mark.parametrize(
    "question",
    [
        # La situación fiscal cambia la respuesta: no es un dato de quien pregunta.
        "Soy monotributista, ¿qué letra llevan mis facturas?",
        "Soy Monotributista, ¿qué letra llevan mis facturas?",
        "Soy responsable inscripto y le vendo a un consumidor final, ¿hago factura A o B?",
        "Soy Responsable Inscripto, ¿hago factura A?",
        "Soy de Rosario, ¿dónde pido el CAE?",
        # Montos y números de artículo no son documentos.
        "¿Tengo que facturar ventas de 100.000 pesos?",
        "¿Qué dice el artículo 99 de la RG 4291?",
        "¿Cómo va el pedido del CAE?",
        "¿Cómo se pide el CAEA?",
    ],
)
def test_keeps_what_can_change_the_answer(question: str) -> None:
    assert search_text(question) == question


def test_capitalizes_what_is_left() -> None:
    # El vector cambia con la mayúscula: "soy responsable..." se parecía 0,529 a su norma y
    # "Soy responsable...", 0,557 (ADR-0019).
    assert search_text("Hola, ¿qué es el CAE?") == "¿Qué es el CAE?"


def test_keeps_the_situation_after_a_greeting() -> None:
    assert (
        search_text("Hola, soy monotributista. ¿Qué letra llevan mis facturas?")
        == "Soy monotributista. ¿Qué letra llevan mis facturas?"
    )


@pytest.mark.parametrize("question", ["Hola", "Soy Juana Pérez.", "  ¿Cómo va?  "])
def test_returns_the_question_when_nothing_is_left(question: str) -> None:
    assert search_text(question) == question.strip()
