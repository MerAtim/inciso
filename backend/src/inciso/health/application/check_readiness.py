"""Caso de uso: verificar si la API está lista para atender pedidos."""

import asyncio
from dataclasses import dataclass
from typing import Protocol


class DatabaseProbe(Protocol):
    """Puerto: responde si la base de datos está disponible."""

    async def is_reachable(self) -> bool: ...


class ModelServerProbe(Protocol):
    """Puerto: responde si el servidor de modelos de IA está disponible."""

    async def is_reachable(self) -> bool: ...


@dataclass(frozen=True, slots=True)
class ReadinessReport:
    database: bool
    model_server: bool

    @property
    def ready(self) -> bool:
        return self.database and self.model_server


class CheckReadiness:
    def __init__(self, database: DatabaseProbe, model_server: ModelServerProbe) -> None:
        self._database = database
        self._model_server = model_server

    async def execute(self) -> ReadinessReport:
        # Las dos consultas corren a la vez: el tiempo de respuesta es el de la más lenta,
        # no la suma de ambas.
        async with asyncio.TaskGroup() as group:
            database = group.create_task(self._database.is_reachable())
            model_server = group.create_task(self._model_server.is_reachable())
        return ReadinessReport(database=database.result(), model_server=model_server.result())
