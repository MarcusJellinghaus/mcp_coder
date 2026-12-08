"""Hub UI test setup: offscreen Qt platform, window, tray and ``opened_urls`` fixtures.

The platform is set at import, before pytest-qt creates the QApplication, so
unattended runs (CI, executors, desktops) never open a window. No PySide6
import at module level: the tests skip at module level where Qt is not
installed, so Qt and ``hub.ui`` are imported inside the fixture bodies.

No test touches the real system tray: ``tray_available`` is forced ``False``
unless a test requests ``fake_tray`` (before ``make_hub_window``).
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.options import HubOptions
from tests.hub.conftest import FakeEngine

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(name="make_hub_window")
def fixture_make_hub_window(qtbot: Any, tmp_path: Path) -> Callable[..., Any]:
    """Return ``build(engine=None, options=HubOptions()) -> HubMainWindow``.

    The default engine is a ``FakeEngine`` with its store under ``tmp_path``;
    the engine publishes through a fresh ``QtSnapshotBridge``.
    """
    from mcp_coder.hub.ui.adapter import QtSnapshotBridge
    from mcp_coder.hub.ui.main_window import HubMainWindow

    def build(engine: Any = None, options: HubOptions | None = None) -> Any:
        if engine is None:
            engine = FakeEngine(settings_path=tmp_path / "hub.json")
        bridge = QtSnapshotBridge()
        engine.on_snapshot = bridge.on_snapshot
        window = HubMainWindow(engine, bridge, options or HubOptions())
        qtbot.addWidget(window)
        return window

    return build


@pytest.fixture(name="hub_window")
def fixture_hub_window(make_hub_window: Callable[..., Any]) -> Any:
    """A ``HubMainWindow`` over a default ``FakeEngine`` (not shown)."""
    return make_hub_window()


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


@pytest.fixture(autouse=True, name="_no_system_tray")
def fixture_no_tray(monkeypatch: pytest.MonkeyPatch) -> None:
    """Report no system tray, so windows never create a real tray icon."""
    try:
        from mcp_coder.hub.ui import tray
    except ImportError:
        return
    monkeypatch.setattr(tray, "tray_available", lambda: False)


@pytest.fixture(name="fake_tray")
def fixture_fake_tray(qapp: Any, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    """Make the tray available with a recording fake tray class; return the class.

    ``FakeTray.instances`` lists the icons created in the test. The
    application's ``quitOnLastWindowClosed`` is restored afterwards.
    """
    from PySide6.QtCore import QObject, Signal

    from mcp_coder.hub.ui import tray

    class FakeTray(QObject):  # pylint: disable=invalid-name  # Qt method names
        """Records what the hub sets on its tray icon."""

        activated = Signal(object)
        messageClicked = Signal()
        instances: list[Any] = []

        def __init__(self, parent: Any = None) -> None:
            super().__init__(parent)
            self.icons: list[Any] = []
            self.tooltips: list[str] = []
            self.menu: Any = None
            self.visible = False
            self.messages: list[tuple[str, str]] = []
            FakeTray.instances.append(self)

        def setIcon(self, icon: Any) -> None:
            """Record the icon."""
            self.icons.append(icon)

        def setToolTip(self, text: str) -> None:
            """Record the tooltip."""
            self.tooltips.append(text)

        def setContextMenu(self, menu: Any) -> None:
            """Keep the context menu."""
            self.menu = menu

        def show(self) -> None:
            """Mark the icon shown."""
            self.visible = True

        def hide(self) -> None:
            """Mark the icon hidden."""
            self.visible = False

        def showMessage(self, title: str, text: str, *_args: Any) -> None:
            """Record a balloon message."""
            self.messages.append((title, text))

    monkeypatch.setattr(tray, "TRAY_CLASS", FakeTray)
    monkeypatch.setattr(tray, "tray_available", lambda: True)
    saved = qapp.quitOnLastWindowClosed()
    yield FakeTray
    qapp.setQuitOnLastWindowClosed(saved)
