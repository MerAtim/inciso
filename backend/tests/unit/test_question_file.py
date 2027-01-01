import pytest

from inciso.evaluation.domain.question import ProvisionKey, QuestionKind
from inciso.evaluation.infrastructure.question_file import parse_questions

VALID = """
[[questions]]
id = "fe-001"
kind = "directa"
question = "¿Qué letra lleva la factura?"
expected = [{ norm = "RG 1415/2003", provision = "Artículo 16°" }]
answer = "La C."

[[questions]]
id = "fe-002"
kind = "parafraseada"
question = "¿Qué datos van en la factura?"
expected = [{ norm = "RG 1415/2003", annex = "Anexo II", provision = "A - DATOS" }]
answer = "Los del anexo."

[[questions]]
id = "sr-001"
kind = "sin_respuesta"
question = "¿Cuándo vence Ganancias?"
expected = []
answer = "Fuera del corpus."
"""


def _entry(**fields: str) -> str:
    values = {
        "id": '"fe-001"',
        "kind": '"directa"',
        "question": '"¿Algo?"',
        "expected": '[{ norm = "RG 1415/2003", provision = "Artículo 1°" }]',
        "answer": '"Sí."',
    } | fields
    return "[[questions]]\n" + "\n".join(f"{k} = {v}" for k, v in values.items() if v)


def test_reads_questions_with_their_expected_provisions() -> None:
    first, second, third = parse_questions(VALID)

    assert first.kind is QuestionKind.DIRECT
    assert first.expected == (ProvisionKey("RG 1415/2003", "Artículo 16°"),)
    assert second.expected == (ProvisionKey("RG 1415/2003", "A - DATOS", "Anexo II"),)
    assert third.kind is QuestionKind.UNANSWERABLE
    assert third.expected == ()


@pytest.mark.parametrize(
    ("text", "error"),
    [
        ("", "no tiene preguntas"),
        (_entry(answer=""), "los campos deben ser"),
        (_entry(question='"  "'), "textos no vacíos"),
        (_entry(kind='"capciosa"'), "tipo desconocido"),
        (_entry(expected='"Artículo 1°"'), "debe ser una lista"),
        (_entry(expected='[{ norm = "RG 1415/2003" }]'), "norm, provision"),
        (_entry(expected='[{ norm = "RG 1415/2003", provision = 1 }]'), "norm, provision"),
        (_entry(expected="[]"), "lleva al menos una disposición"),
        (_entry(kind='"sin_respuesta"'), "no lleva disposiciones esperadas"),
        (_entry(kind='"sin_respuesta_validacion"'), "no lleva disposiciones esperadas"),
        (_entry() + "\n" + _entry(), "repite ids: fe-001"),
    ],
    ids=[
        "vacio",
        "falta-campo",
        "pregunta-en-blanco",
        "tipo-desconocido",
        "expected-no-lista",
        "falta-provision",
        "provision-no-texto",
        "sin-esperadas",
        "sin-respuesta-con-esperadas",
        "validacion-sin-respuesta-con-esperadas",
        "id-repetido",
    ],
)
def test_rejects_malformed_sets(text: str, error: str) -> None:
    with pytest.raises(ValueError, match=error):
        parse_questions(text)


@pytest.mark.parametrize(
    "expected", ["[]", '[{ norm = "RG 1415/2003", provision = "Artículo 1°" }]']
)
def test_a_trap_may_or_may_not_expect_provisions(expected: str) -> None:
    (trap,) = parse_questions(_entry(kind='"trampa"', expected=expected))

    assert trap.kind is QuestionKind.TRAP
    assert not trap.kind.measures_retrieval
