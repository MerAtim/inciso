"""Piezas en memoria para los tests de la búsqueda."""

from collections.abc import Mapping, Sequence

from inciso.normativa.application.search_normativa import StoredFragment
from inciso.normativa.domain.embedding import Embedding

URL = "https://www.argentina.gob.ar/normativa/nacional/resoluci%C3%B3n-4291-2018-312759"


def stored(id_: int, provision: str, norm: str = "RG 4291/2018") -> StoredFragment:
    return StoredFragment(id_, norm, provision, None, (), f"Texto del {provision}.", URL)


class FakeFragmentIndex:
    """Devuelve rankings fijos y anota qué le pidieron."""

    def __init__(
        self,
        fragments: Sequence[StoredFragment],
        *,
        semantic: Sequence[tuple[int, float]] = (),
        lexical: Mapping[str, Sequence[int]] | None = None,
    ) -> None:
        self._fragments = {fragment.id: fragment for fragment in fragments}
        self._semantic = list(semantic)
        self._lexical = lexical or {}
        self.queries: list[Embedding] = []
        self.limits: list[int] = []

    async def semantic(self, query: Embedding, limit: int) -> list[tuple[int, float]]:
        self.queries.append(query)
        self.limits.append(limit)
        return self._semantic[:limit]

    async def lexical(self, text: str, limit: int) -> list[int]:
        self.limits.append(limit)
        return list(self._lexical.get(text, ()))[:limit]

    async def fetch(self, ids: Sequence[int]) -> list[StoredFragment]:
        return [self._fragments[i] for i in ids if i in self._fragments]
