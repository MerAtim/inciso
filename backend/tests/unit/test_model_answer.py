import json

import pytest

from inciso.answering.domain.model_answer import (
    AnswerFormatError,
    Citation,
    ModelAnswer,
    find_quote,
    normalize,
    parse_model_answer,
    quote_appears_in,
)


def test_reads_an_answer_with_citations() -> None:
    raw = json.dumps(
        {
            "found": True,
            "answer": "  Cinco días.  ",
            "citations": [{"fragment": 2, "quote": "CINCO (5) días"}],
        }
    )

    assert parse_model_answer(raw) == ModelAnswer(
        True, "Cinco días.", (Citation(2, "CINCO (5) días"),)
    )


def test_reads_not_found() -> None:
    answer = parse_model_answer('{"found": false, "answer": "", "citations": []}')

    assert answer == ModelAnswer(False, "", ())


@pytest.mark.parametrize(
    "raw",
    [
        "no es json",
        "[]",
        '{"found": true, "answer": "x"}',
        '{"found": "sí", "answer": "x", "citations": []}',
        '{"found": true, "answer": 3, "citations": []}',
        '{"found": true, "answer": "x", "citations": {}}',
        '{"found": true, "answer": "x", "citations": ["frase"]}',
        '{"found": true, "answer": "x", "citations": [{"fragment": "1", "quote": "a"}]}',
        '{"found": true, "answer": "x", "citations": [{"fragment": true, "quote": "a"}]}',
        '{"found": true, "answer": "x", "citations": [{"fragment": 1}]}',
    ],
)
def test_rejects_output_without_the_requested_format(raw: str) -> None:
    with pytest.raises(AnswerFormatError):
        parse_model_answer(raw)


def test_normalize_ignores_case_and_spacing() -> None:
    assert normalize("  CINCO (5)\n  días ") == "cinco (5) días"


@pytest.mark.parametrize(
    ("quote", "expected"),
    [
        ("cinco (5) días corridos", True),
        ("CINCO  (5)\ndías", True),
        ("diez (10) días", False),
        ("   ", False),
    ],
)
def test_a_quote_must_be_copied_from_the_text(quote: str, expected: bool) -> None:
    text = "Podrá efectuarse dentro de los CINCO (5) días corridos posteriores."

    assert quote_appears_in(quote, text) is expected


@pytest.mark.parametrize(
    ("quote", "text", "expected"),
    [
        ("cinco (5) días", "Dentro de los CINCO (5)\n  días corridos.", "CINCO (5)\n  días"),
        ("  dentro de  ", "Dentro de los cinco.", "Dentro de"),
        ("strasse", "Calle STRAßE 1", "STRAßE"),  # casefold de una letra que da dos
        ("diez días", "Dentro de cinco días.", None),
        ("   ", "Dentro de cinco días.", None),
    ],
)
def test_finds_where_the_quote_is_in_the_original_text(
    quote: str, text: str, expected: str | None
) -> None:
    span = find_quote(quote, text)

    assert (None if span is None else text[span[0] : span[1]]) == expected
