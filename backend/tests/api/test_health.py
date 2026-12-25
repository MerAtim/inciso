from fastapi import status
from fastapi.testclient import TestClient

from inciso.config import Settings
from inciso.main import create_app
from tests.fakes import FakeProbe


def _client(
    settings: Settings, *, database_reachable: bool = True, model_server_reachable: bool = True
) -> TestClient:
    app = create_app(
        settings,
        database_probe=FakeProbe(reachable=database_reachable),
        model_server_probe=FakeProbe(reachable=model_server_reachable),
    )
    return TestClient(app)


def test_live_returns_ok(settings: Settings) -> None:
    with _client(settings) as client:
        response = client.get("/api/health/live")

    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {"status": "ok"}


def test_ready_returns_ok_when_every_dependency_is_reachable(settings: Settings) -> None:
    with _client(settings) as client:
        response = client.get("/api/health/ready")

    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {"status": "ok", "database": "ok", "model_server": "ok"}


def test_ready_returns_503_when_database_is_unreachable(settings: Settings) -> None:
    with _client(settings, database_reachable=False) as client:
        response = client.get("/api/health/ready")

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json() == {
        "status": "unavailable",
        "database": "unavailable",
        "model_server": "ok",
    }


def test_ready_returns_503_when_model_server_is_unreachable(settings: Settings) -> None:
    with _client(settings, model_server_reachable=False) as client:
        response = client.get("/api/health/ready")

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json() == {
        "status": "unavailable",
        "database": "ok",
        "model_server": "unavailable",
    }


def test_docs_are_published_outside_production(settings: Settings) -> None:
    with _client(settings) as client:
        assert client.get("/api/docs").status_code == status.HTTP_200_OK
        assert client.get("/api/openapi.json").status_code == status.HTTP_200_OK


def test_docs_are_hidden_in_production(settings: Settings) -> None:
    production = settings.model_copy(update={"environment": "production"})

    with _client(production) as client:
        assert client.get("/api/docs").status_code == status.HTTP_404_NOT_FOUND
        assert client.get("/api/openapi.json").status_code == status.HTTP_404_NOT_FOUND


def test_default_wiring_uses_real_probes(settings: Settings) -> None:
    """Sin reemplazos, la app arma el motor de la base y el cliente de Ollama, y los libera."""
    with TestClient(create_app(settings)) as client:
        response = client.get("/api/health/live")

    assert response.status_code == status.HTTP_200_OK
