"""Hub UI test setup: offscreen Qt platform and the ``hub_window`` fixtures.

The platform is set at import, before pytest-qt creates the QApplication, so
unattended runs (CI, executors, desktops) never open a window. No PySide6
import at module level: the tests skip at module level where Qt is not
installed, so Qt and ``hub.ui`` are imported inside the fixture bodies.
"""

from __future__ import annotations

import os
from collections.abc import Callable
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
