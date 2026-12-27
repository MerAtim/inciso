"""La verificación de una cita: el corazón de la defensa del ADR-0010."""

from collections.abc import Sequence

from inciso.answering.application.prompt import as_data
from inciso.answering.domain.model_answer import Citation, quote_appears_in
from inciso.normativa.application.search_normativa import StoredFragment


def citation_is_verified(citation: Citation, fragments: Sequence[StoredFragment]) -> bool:
    """Si el fragmento citado es uno de los que recibió el modelo y la frase está copiada de
    él, tal como se le mostró."""
    if not 1 <= citation.fragment <= len(fragments):
        return False
    fragment = fragments[citation.fragment - 1]
    return quote_appears_in(citation.quote, as_data("\n".join([*fragment.headings, fragment.text])))
