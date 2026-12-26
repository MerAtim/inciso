import math

import pytest

from inciso.normativa.domain.embedding import MAX_DIMENSIONS, Embedding


def test_dimensions_are_the_number_of_values() -> None:
    assert Embedding("bge-m3", (0.1, -0.2, 0.3)).dimensions == 3


@pytest.mark.parametrize(
    ("model", "values"),
    [
        ("", (0.1,)),
        ("   ", (0.1,)),
        ("bge-m3", ()),
        ("bge-m3", (0.0,) * (MAX_DIMENSIONS + 1)),
        ("bge-m3", (0.1, math.nan)),
        ("bge-m3", (math.inf,)),
    ],
    ids=["sin-modelo", "modelo-en-blanco", "vacio", "demasiado-largo", "nan", "infinito"],
)
def test_rejects_invalid_vectors(model: str, values: tuple[float, ...]) -> None:
    with pytest.raises(ValueError, match="vector"):
        Embedding(model, values)


def test_accepts_the_largest_vector_the_table_can_store() -> None:
    assert Embedding("bge-m3", (0.0,) * MAX_DIMENSIONS).dimensions == MAX_DIMENSIONS
