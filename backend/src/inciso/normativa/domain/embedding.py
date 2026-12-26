"""Vector de un texto: lo que permite buscar por significado y no solo por palabras."""

import math
from dataclasses import dataclass

# El mismo tope que la tabla de vectores (ADR-0007): un vector más largo no se podría guardar.
MAX_DIMENSIONS = 4096


@dataclass(frozen=True, slots=True)
class Embedding:
    """Vector calculado por un modelo. Vectores de modelos distintos no son comparables,
    por eso cada uno lleva el nombre del modelo que lo calculó."""

    model: str
    values: tuple[float, ...]

    def __post_init__(self) -> None:
        if not self.model.strip():
            msg = "El vector necesita el nombre del modelo que lo calculó"
            raise ValueError(msg)
        if not 1 <= len(self.values) <= MAX_DIMENSIONS:
            size = len(self.values)
            msg = f"El vector tiene {size} dimensiones; se admiten de 1 a {MAX_DIMENSIONS}"
            raise ValueError(msg)
        if not all(math.isfinite(value) for value in self.values):
            msg = "El vector tiene valores que no son números finitos"
            raise ValueError(msg)

    @property
    def dimensions(self) -> int:
        return len(self.values)
