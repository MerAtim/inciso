import pytest

from inciso.health.application.check_readiness import CheckReadiness
from tests.fakes import FakeProbe

pytestmark = pytest.mark.anyio


async def test_ready_when_every_dependency_is_reachable() -> None:
    database = FakeProbe(reachable=True)
    model_server = FakeProbe(reachable=True)

    report = await CheckReadiness(database, model_server).execute()

    assert report.ready
    assert report.database
    assert report.model_server
    assert database.calls == 1
    assert model_server.calls == 1


async def test_not_ready_when_database_is_unreachable() -> None:
    report = await CheckReadiness(FakeProbe(reachable=False), FakeProbe(reachable=True)).execute()

    assert not report.ready
    assert not report.database
    assert report.model_server


async def test_not_ready_when_model_server_is_unreachable() -> None:
    report = await CheckReadiness(FakeProbe(reachable=True), FakeProbe(reachable=False)).execute()

    assert not report.ready
    assert report.database
    assert not report.model_server
