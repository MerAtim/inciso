"""La verificación de una cita: el corazón de la defensa del ADR-0010."""

from collections.abc import Sequence

from inciso.answering.application.prompt import as_data
from inciso.answering.domain.model_answer import Citation, find_quote
from inciso.normativa.application.search_normativa import StoredFragment


def verified_quote(citation: Citation, fragments: Sequence[StoredFragment]) -> str | None:
    """Si el fragmento citado es uno de los que recibió el modelo y la frase está copiada de
    él, tal como se le mostró, el pedazo del texto guardado que coincide; si no, None."""
    if not 1 <= citation.fragment <= len(fragments):
        return None
    fragment = fragments[citation.fragment - 1]
    shown = "\n".join([*fragment.headings, fragment.text])
    span = find_quote(citation.quote, as_data(shown))
    if span is None:
        return None
    # as_data cambia un carácter por otro, sin mover nada: el pedazo está en el mismo lugar
    # del texto guardado.
    start, end = span
    return shown[start:end]


def citation_is_verified(citation: Citation, fragments: Sequence[StoredFragment]) -> bool:
    return verified_quote(citation, fragments) is not None
