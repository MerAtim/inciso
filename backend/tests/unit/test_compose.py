"""El compose publica sus puertos solo en la máquina local (ADR-0010).

La base y Jaeger no tienen usuarios propios: Jaeger muestra las trazas a quien llegue a su
puerto. Abiertos en todas las interfaces, los vería cualquiera en la misma red.
"""

import re
from pathlib import Path

COMPOSE = Path(__file__).parents[3] / "docker-compose.yml"
PORT = re.compile(r'^\s+-\s+"([^"]+)"\s*$')


def published_ports() -> list[str]:
    ports: list[str] = []
    inside = False
    for line in COMPOSE.read_text(encoding="utf-8").splitlines():
        if line.strip() == "ports:":
            inside = True
        elif inside and (match := PORT.match(line)):
            ports.append(match.group(1))
        elif inside and not line.strip().startswith("#"):
            inside = False
    return ports


def test_every_port_is_published_only_on_localhost() -> None:
    ports = published_ports()

    assert len(ports) == 3
    assert all(port.startswith("127.0.0.1:") for port in ports), ports
