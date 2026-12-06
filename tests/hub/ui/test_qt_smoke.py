"""Qt smoke test: pytest-qt and PySide6 load and a widget shows offscreen.

Selected by ``-m hub_ui_integration``; skips where the ``hub-test`` extra is
not installed.
"""

from typing import Any

import pytest

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")


def test_widget_shows_offscreen(qtbot: Any) -> None:
    widget = QtWidgets.QWidget()
    qtbot.addWidget(widget)
    with qtbot.waitExposed(widget):
        widget.show()
    assert widget.isVisible()
    widget.close()
