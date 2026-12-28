"""Límites del endpoint de consultas (ADR-0013): frecuencia por cliente y consultas simultáneas.

Viven en memoria del proceso: alcanzan mientras la API corra en un solo proceso. Con varios
procesos o instancias, cada uno contaría por su lado y hay que pasarlos a un almacén compartido.
"""

import math
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

# Cada cuántos clientes guardados se barren los que ya no tienen consultas en la ventana:
# sin barrido, un cliente que no vuelve queda en memoria para siempre.
SWEEP_THRESHOLD = 1000


class RateLimiter:
    """Ventana deslizante: cada cliente puede hacer `max_requests` consultas cada
    `window_seconds`. Cuenta las consultas aceptadas, aunque después reciban 503: así,
    reintentar en un bucle no es gratis."""

    def __init__(
        self,
        max_requests: int,
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max_requests = max_requests
        self._window = window_seconds
        self._clock = clock
        self._requests: dict[str, deque[float]] = {}

    def acquire(self, client: str) -> int | None:
        """Registra una consulta del cliente y devuelve None, o, si ya llegó al límite, los
        segundos que tiene que esperar (al menos 1), sin registrarla."""
        now = self._clock()
        if len(self._requests) >= SWEEP_THRESHOLD:
            self._sweep(now)
        times = self._requests.setdefault(client, deque())
        self._forget_old(times, now)
        if len(times) >= self._max_requests:
            return max(1, math.ceil(times[0] + self._window - now))
        times.append(now)
        return None

    def tracked_clients(self) -> int:
        return len(self._requests)

    def _forget_old(self, times: deque[float], now: float) -> None:
        while times and times[0] <= now - self._window:
            times.popleft()

    def _sweep(self, now: float) -> None:
        for client in list(self._requests):
            times = self._requests[client]
            self._forget_old(times, now)
            if not times:
                del self._requests[client]


class ConcurrencyLimit:
    """Tope de consultas en curso. No hace cola: si está lleno, la consulta se rechaza en el
    momento, porque esperar un minuto por cada una que hay adelante no le sirve a nadie."""

    def __init__(self, max_active: int) -> None:
        self._max_active = max_active
        self._active = 0

    def try_acquire(self) -> bool:
        if self._active >= self._max_active:
            return False
        self._active += 1
        return True

    def release(self) -> None:
        self._active -= 1

    @property
    def active(self) -> int:
        return self._active


@dataclass(frozen=True)
class QueryLimits:
    rate: RateLimiter
    concurrency: ConcurrencyLimit
