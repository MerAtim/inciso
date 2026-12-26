"""Fusión de rankings: junta los resultados de varias búsquedas en un solo orden."""

from collections.abc import Hashable, Sequence

# Valor del artículo original de RRF (Cormack, Clarke y Büttcher, 2009). Cuanto más grande,
# menos pesa la diferencia entre los primeros puestos.
DEFAULT_RRF_K = 60


def reciprocal_rank_fusion[T: Hashable](
    rankings: Sequence[Sequence[T]], *, k: int = DEFAULT_RRF_K
) -> list[tuple[T, float]]:
    """Cada ranking aporta 1 / (k + puesto) a cada elemento que trae.

    Solo usa los puestos, no los puntajes: el parecido de los vectores y el puntaje del
    texto completo están en escalas distintas y no se pueden sumar directamente. Un
    elemento que aparece arriba en las dos listas queda primero. Los empates se desempatan
    por el orden en que aparecieron, para que el resultado sea siempre el mismo.
    """
    if k < 1:
        msg = "k tiene que ser al menos 1"
        raise ValueError(msg)
    scores: dict[T, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1 / (k + rank)
    return sorted(scores.items(), key=lambda pair: pair[1], reverse=True)
