"""``HubTreeView``: one DEBUG summary of the repaint costs per window."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from typing import Any

import pytest

from mcp_coder.hub.core.columns import COLUMNS
from tests.hub.builders import make_row, make_snapshot

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

LOGGER = "mcp_coder.hub.ui.tree_view"
SUMMARY = re.compile(
    r"Tree repaints: (\d+) in (\d+\.\d) s, wall (\d+\.\d) ms total"
    r" / (\d+\.\d) ms max, \d+\.\d ms CPU"
)
STEP = 0.01
"""Seconds the fake clock advances per reading: each repaint takes 10 ms wall."""


class _Clock:
    """Fake ``perf_counter``: advances ``STEP`` per reading; ``jump`` skips ahead."""

    def __init__(self) -> None:
        self.now = 0.0
        self.calls = 0

    def __call__(self) -> float:
        self.calls += 1
        value = self.now
        self.now += STEP
        return value

    def jump(self, seconds: float) -> None:
        self.now += seconds


def _view(qtbot: Any, clock: _Clock | None = None) -> Any:
    from PySide6.QtWidgets import QApplication

    from mcp_coder.hub.ui.tree_model import HubTreeModel
    from mcp_coder.hub.ui.tree_view import HubTreeView

    model = HubTreeModel(sorted(COLUMNS, key=lambda c: c.order))
    model.apply_snapshot(make_snapshot(rows=[make_row()]))
    view = HubTreeView() if clock is None else HubTreeView(clock=clock)
    qtbot.addWidget(view)
    view.setModel(model)
    view.show()
    qtbot.waitExposed(view)
    QApplication.processEvents()
    return view


def _messages(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == LOGGER]


def _repaint(view: Any, times: int) -> None:
    for _ in range(times):
        view.viewport().repaint()


def test_repaints_within_the_window_log_nothing(
    qtbot: Any, caplog: pytest.LogCaptureFixture
) -> None:
    clock = _Clock()
    view = _view(qtbot, clock)
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    caplog.clear()

    _repaint(view, 3)

    assert not _messages(caplog)
    assert clock.calls >= 6


def test_first_repaint_after_the_window_logs_one_summary(
    qtbot: Any, caplog: pytest.LogCaptureFixture
) -> None:
    from mcp_coder.hub.ui.tree_view import REPAINT_WINDOW_SECONDS

    clock = _Clock()
    view = _view(qtbot, clock)
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    caplog.clear()
    _repaint(view, 3)
    clock.jump(REPAINT_WINDOW_SECONDS)

    _repaint(view, 1)

    messages = _messages(caplog)
    assert len(messages) == 1
    assert all(r.levelno == logging.DEBUG for r in caplog.records if r.name == LOGGER)
    match = SUMMARY.fullmatch(messages[0])
    assert match is not None, messages[0]
    count = int(match.group(1))
    assert count >= 4
    assert float(match.group(2)) >= REPAINT_WINDOW_SECONDS
    assert float(match.group(3)) == pytest.approx(count * STEP * 1000)
    assert float(match.group(4)) == pytest.approx(STEP * 1000)


def test_a_summary_opens_a_new_window(
    qtbot: Any, caplog: pytest.LogCaptureFixture
) -> None:
    from mcp_coder.hub.ui.tree_view import REPAINT_WINDOW_SECONDS

    clock = _Clock()
    view = _view(qtbot, clock)
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    caplog.clear()
    _repaint(view, 1)
    clock.jump(REPAINT_WINDOW_SECONDS)
    _repaint(view, 1)
    assert len(_messages(caplog)) == 1

    _repaint(view, 3)

    assert len(_messages(caplog)) == 1


def test_repaint_measures_and_logs_nothing_at_info(
    qtbot: Any, caplog: pytest.LogCaptureFixture
) -> None:
    clock = _Clock()
    view = _view(qtbot, clock)
    caplog.set_level(logging.INFO, logger=LOGGER)
    caplog.clear()
    clock.calls = 0

    _repaint(view, 3)

    assert not _messages(caplog)
    assert clock.calls == 0


def test_hub_window_tree_is_a_hub_tree_view(
    make_hub_window: Callable[..., Any],
) -> None:
    from mcp_coder.hub.ui.tree_view import HubTreeView

    assert isinstance(make_hub_window().tree, HubTreeView)
