"""El texto con que se busca: la pregunta sin los saludos ni los datos de quien pregunta
(ADR-0019). Un nombre o un CUIT no están en ninguna norma y alejan la pregunta de la que la
responde. Lo que cambia la respuesta, como "soy monotributista", queda."""

import re

# Palabras que después de "soy" dicen la situación fiscal, no el nombre: aunque vengan con
# mayúscula, cambian la respuesta y se quedan.
_ROLES = (
    "monotributista|responsable|exento|exenta|consumidor|consumidora|contador|contadora|"
    "comerciante|sujeto|empleador|empleadora|proveedor|proveedora|importador|importadora|"
    "exportador|exportadora|productor|productora|prestador|prestadora|emisor|emisora"
)
_WORD = r"[A-ZÁÉÍÓÚÑÜ][a-záéíóúñü]+"
_NAME = rf"(?!(?i:{_ROLES})\b){_WORD}(?:\s+(?:de\s+(?:la\s+|los\s+)?|del\s+)?{_WORD}){{0,3}}"

_GREETING = re.compile(
    r"(?i:hola|buen\s+d[ií]a|buenos\s+d[ií]as|buenas\s+tardes|buenas\s+noches|buenas|"
    r"qu[eé]\s+tal|saludos)\b[\s,.;:!¡]*"
)
_HOW_ARE_YOU = re.compile(
    r"(?i:¿?\s*c[oó]mo\s+(?:va|and[aá]s|anda|andan|est[aá]s?|est[aá]n)\s*\?)\s*"
)
# El nombre termina en un signo, en "y" o en el final: así "Soy Juana, ..." se saca entero.
_INTRODUCTION = re.compile(
    rf"(?i:soy|me\s+llamo|mi\s+nombre\s+es)\s+{_NAME}(?=\s*(?:[,.;:(]|y\s|$))[\s,.;:]*"
)
# CUIT o CUIL con guiones (20-12345678-9) en cualquier parte; con su nombre adelante, también
# sin guiones y el DNI. Un número suelto no se toca: puede ser un monto.
_ID = re.compile(
    r"\(?\s*(?:(?i:(?:y\s+)?(?:mi\s+)?(?:cuit|cuil|dni)(?:\s+(?:n[°º.]?|nro\.?|n[uú]mero))?"
    r"(?:\s+es)?)[\s:]*(?:\d{2}-?\d{8}-?\d|\d{1,2}\.?\d{3}\.?\d{3})|\b\d{2}-\d{8}-\d\b)\s*\)?"
)
_LEADING = re.compile(r"(?:[\s,.;:!¡)]+|(?i:y)\s+)")


def search_text(question: str) -> str:
    """La pregunta sin saludos, presentaciones con nombre ni números de CUIT, CUIL o DNI. Si
    no queda nada, la pregunta como vino."""
    text = _ID.sub(" ", question)
    while True:
        before = text
        text = _LEADING.sub("", text, count=1) if _LEADING.match(text) else text
        for pattern in (_GREETING, _HOW_ARE_YOU, _INTRODUCTION):
            if match := pattern.match(text):
                text = text[match.end() :]
        if text == before:
            break
    text = re.sub(r"\s+(?=[?,.;:!])", "", re.sub(r"\s{2,}", " ", text)).strip()
    if not any(char.isalpha() for char in text):
        return question.strip()
    if text == question.strip():
        return text
    # Lo que queda arranca en minúscula ("¿puedo...", "soy monotributista..."): el vector
    # cambia con la mayúscula, y la pregunta sin saludo se escribe con ella.
    first = next(i for i, char in enumerate(text) if char.isalpha())
    return text[:first] + text[first].upper() + text[first + 1 :]
