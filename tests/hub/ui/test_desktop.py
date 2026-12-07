"""``open_path`` and Settings → Open config."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.results import ActionResult
from tests.hub.conftest import FakeActionRunner, FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")


@pytest.fixture(name="opened_urls")
def fixture_opened_urls(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """Record every URL ``QDesktopServices.openUrl`` gets; report success."""
    from PySide6.QtGui import QDesktopServices

    urls: list[Any] = []

    def open_url(url: Any) -> bool:
        urls.append(url)
        return True

    monkeypatch.setattr(QDesktopServices, "openUrl", staticmethod(open_url))
    return urls


def test_open_path_opens_a_file_and_a_folder(
    opened_urls: list[Any], tmp_path: Path
) -> None:
    from PySide6.QtCore import QUrl

    from mcp_coder.hub.ui.desktop import open_path

    assert open_path(tmp_path / "f.toml") is True
    assert open_path(tmp_path) is True
    assert opened_urls == [
        QUrl.fromLocalFile(str(tmp_path / "f.toml")),
        QUrl.fromLocalFile(str(tmp_path)),
    ]


def test_open_path_returns_qt_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from PySide6.QtGui import QDesktopServices

    from mcp_coder.hub.ui.desktop import open_path

    monkeypatch.setattr(QDesktopServices, "openUrl", staticmethod(lambda url: False))
    assert open_path(tmp_path) is False


def test_settings_open_config_opens_the_config_file(
    qtbot: Any,
    opened_urls: list[Any],
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from PySide6.QtCore import QUrl

    from mcp_coder.hub.ui import desktop

    config = tmp_path / "config.toml"
    monkeypatch.setattr(desktop, "get_config_file_path", lambda: config)
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    engine.runner = FakeActionRunner({"open_config": ActionResult(ok=True)})
    window = make_hub_window(engine)

    entry = next(
        a for a in window.menu("Settings").actions() if a.text() == "Open config"
    )
    entry.trigger()
    qtbot.waitUntil(lambda: len(opened_urls) == 1, timeout=2000)
    assert engine.runner.calls == [("open_config", None, None)]
    assert opened_urls == [QUrl.fromLocalFile(str(config))]


def test_open_config_logs_when_nothing_opens(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    from mcp_coder.hub.ui import desktop

    config = tmp_path / "config.toml"
    monkeypatch.setattr(desktop, "get_config_file_path", lambda: config)
    monkeypatch.setattr(desktop, "open_path", lambda path: False)
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    with caplog.at_level("WARNING", logger=desktop.__name__):
        desktop.open_config(ActionResult(ok=True), None, None, engine, _no_run)
    assert f"Could not open {config}" in caplog.text


def test_open_config_failed_result_opens_nothing(
    opened_urls: list[Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from mcp_coder.hub.ui import desktop

    monkeypatch.setattr(desktop, "get_config_file_path", lambda: tmp_path / "c.toml")
    engine = FakeEngine(settings_path=tmp_path / "hub.json")

    desktop.open_config(
        ActionResult(ok=False, message="hub is stopping"), None, None, engine, _no_run
    )

    assert not opened_urls


def _no_run(action_id: str, key: Any, repo: Any) -> None:
    del action_id, key, repo
