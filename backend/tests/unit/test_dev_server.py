import asyncio
import sys
from collections.abc import Coroutine
from typing import Any

import pytest

from inciso import dev_server


def test_windows_uses_selector_event_loop() -> None:
    assert dev_server.loop_factory_for("win32") is asyncio.SelectorEventLoop


@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_other_platforms_keep_the_default_loop(platform: str) -> None:
    assert dev_server.loop_factory_for(platform) is None


def test_main_serves_with_the_platform_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[object] = []

    def fake_run(coroutine: Coroutine[Any, Any, None], *, loop_factory: object) -> None:
        coroutine.close()
        calls.append(loop_factory)

    monkeypatch.setattr(dev_server, "create_app", object)
    monkeypatch.setattr(asyncio, "run", fake_run)
    monkeypatch.setattr(sys, "platform", "win32")

    dev_server.main()

    assert calls == [asyncio.SelectorEventLoop]


def test_the_logs_include_those_of_inciso() -> None:
    config = dev_server.log_config()

    assert config["loggers"]["inciso"]["level"] == "INFO"
    assert "uvicorn.access" in config["loggers"]
