"""keep_until_finished: parentless dialogs stay referenced until they finish."""

from __future__ import annotations

from typing import Any

import pytest

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")


def test_dialog_is_released_when_it_finishes(qtbot: Any) -> None:
    from PySide6.QtWidgets import QDialog

    from mcp_coder.hub.ui import keep_alive

    dialog = QDialog()
    qtbot.addWidget(dialog)
    keep_alive.keep_until_finished(dialog)
    assert dialog in keep_alive._open  # pylint: disable=protected-access

    dialog.show()
    dialog.reject()

    assert dialog not in keep_alive._open  # pylint: disable=protected-access
