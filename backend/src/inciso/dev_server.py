"""Servidor de desarrollo local.

Uso: uv run python -m inciso.dev_server

En Windows, asyncio usa por defecto ProactorEventLoop, y psycopg en modo
asíncrono no funciona con él: la API arranca pero no llega a la base. `uvicorn`
desde la línea de comandos no permite elegir otro bucle, así que este arranque
usa SelectorEventLoop en Windows. En Linux (Docker, CI) no cambia nada.
"""

import asyncio
import copy
import sys
from collections.abc import Callable
from typing import Any

import uvicorn

from inciso.main import create_app

type LoopFactory = Callable[[], asyncio.AbstractEventLoop]


def loop_factory_for(platform: str) -> LoopFactory | None:
    """El bucle que necesita psycopg en cada plataforma; None deja el de siempre."""
    return asyncio.SelectorEventLoop if platform == "win32" else None


def log_config() -> dict[str, Any]:
    """La configuración de registros de uvicorn, más la de Inciso: sin esto, uvicorn solo
    muestra los suyos y se pierde el registro de cada consulta (que no guarda la pregunta)."""
    config: dict[str, Any] = copy.deepcopy(uvicorn.config.LOGGING_CONFIG)
    config["loggers"]["inciso"] = {"handlers": ["default"], "level": "INFO", "propagate": False}
    return config


def main() -> None:
    config = uvicorn.Config(create_app(), host="127.0.0.1", port=8000, log_config=log_config())
    asyncio.run(uvicorn.Server(config).serve(), loop_factory=loop_factory_for(sys.platform))


if __name__ == "__main__":
    main()
