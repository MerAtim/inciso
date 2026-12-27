"""Lo que devuelve el modelo de lenguaje y cómo se lee: Python puro, sin dependencias.

El modelo propone una respuesta con citas; el código decide si se puede mostrar (ADR-0010).
Este módulo solo lee la propuesta y compara textos: la decisión vive en el caso de uso.
"""

import json
import re
from dataclasses import dataclass

# Esquema JSON que se le pide al modelo. Ollama lo usa para restringir la salida, pero un
# modelo chico igual puede devolver algo que no lo cumple: por eso se valida al leer.
ANSWER_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "found": {"type": "boolean"},
        "answer": {"type": "string"},
        "citations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "fragment": {"type": "integer"},
                    "quote": {"type": "string"},
                },
                "required": ["fragment", "quote"],
            },
        },
    },
    "required": ["found", "answer", "citations"],
}

_SPACES = re.compile(r"\s+")


class AnswerFormatError(ValueError):
    """La salida del modelo no tiene el formato pedido."""


@dataclass(frozen=True, slots=True)
class Citation:
    """Un fragmento por su número en el contexto (desde 1) y la frase copiada de él."""

    fragment: int
    quote: str


@dataclass(frozen=True, slots=True)
class ModelAnswer:
    found: bool
    text: str
    citations: tuple[Citation, ...]


def parse_model_answer(raw: str) -> ModelAnswer:
    try:
        data = json.loads(raw)
    except ValueError as exc:
        msg = "La salida del modelo no es JSON"
        raise AnswerFormatError(msg) from exc
    if not isinstance(data, dict) or not {"found", "answer", "citations"} <= set(data):
        msg = "Faltan campos en la salida del modelo"
        raise AnswerFormatError(msg)
    found, text, citations = data["found"], data["answer"], data["citations"]
    if not isinstance(found, bool) or not isinstance(text, str) or not isinstance(citations, list):
        msg = "Los campos de la salida del modelo no tienen el tipo pedido"
        raise AnswerFormatError(msg)
    return ModelAnswer(found, text.strip(), tuple(_citation(item) for item in citations))


def _citation(item: object) -> Citation:
    if not isinstance(item, dict):
        msg = "Una cita no es un objeto"
        raise AnswerFormatError(msg)
    fragment, quote = item.get("fragment"), item.get("quote")
    # bool es subclase de int en Python: true no es un número de fragmento.
    if not isinstance(fragment, int) or isinstance(fragment, bool) or not isinstance(quote, str):
        msg = "Una cita no tiene número de fragmento y frase"
        raise AnswerFormatError(msg)
    return Citation(fragment, quote)


def normalize(text: str) -> str:
    """Para comparar una cita con el texto: sin diferencias de mayúsculas ni de espacios."""
    return _SPACES.sub(" ", text).strip().casefold()


def quote_appears_in(quote: str, text: str) -> bool:
    """Si la frase citada está copiada del texto. Una frase vacía no prueba nada."""
    return find_quote(quote, text) is not None


def find_quote(quote: str, text: str) -> tuple[int, int] | None:
    """Dónde empieza y dónde termina, en el texto, el pedazo que coincide con la frase
    citada: lo que se muestra sale del texto guardado, no de la copia del modelo. None si la
    frase no está o está vacía."""
    needle = normalize(quote)
    if not needle:
        return None
    haystack, origin = _normalized_with_origin(text)
    start = haystack.find(needle)
    if start < 0:
        return None
    return origin[start], origin[start + len(needle) - 1] + 1


def _normalized_with_origin(text: str) -> tuple[str, list[int]]:
    """El texto normalizado igual que normalize, y para cada carácter suyo, la posición del
    carácter del texto original del que salió."""
    chars: list[str] = []
    origin: list[int] = []
    for position, char in enumerate(text):
        if char.isspace():
            if chars and chars[-1] != " ":
                chars.append(" ")
                origin.append(position)
            continue
        for folded in char.casefold():  # casefold puede dar más de un carácter: "ß" da "ss"
            chars.append(folded)
            origin.append(position)
    if chars and chars[-1] == " ":
        chars.pop()
        origin.pop()
    return "".join(chars), origin
