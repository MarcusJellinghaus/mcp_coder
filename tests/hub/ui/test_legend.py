"""Help → Legend: the HTML builder and the dialog."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.hub.core.assess.jenkins_cell import JENKINS_CELL, JenkinsCell
from mcp_coder.hub.core.columns.jenkins import (
    FAILED_BG,
    JENKINS_COLUMN,
    RUNNING_BG,
    SUCCESS_BG,
    WAITING_BG,
)
from mcp_coder.hub.core.model import CellMap
from tests.hub.builders import NOW, make_row

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

JENKINS_BGS = (WAITING_BG, RUNNING_BG, SUCCESS_BG, FAILED_BG)


def _light_backgrounds() -> list[str]:
    from mcp_coder.hub.ui.tree_model import ATTENTION_LEVELS

    return [entry.tint for entry in ATTENTION_LEVELS.values()] + list(JENKINS_BGS)


def test_light_legend_has_the_light_swatches() -> None:
    from mcp_coder.hub.ui.legend import legend_html

    html = legend_html(dark=False)
    for colour in _light_backgrounds():
        assert colour == colour.lower()
        assert colour in html


def test_dark_legend_has_the_dark_swatches_only() -> None:
    from mcp_coder.hub.ui.legend import legend_html
    from mcp_coder.hub.ui.theme import DARK_BACKGROUNDS

    html = legend_html(dark=True)
    for colour in _light_backgrounds():
        assert DARK_BACKGROUNDS[colour] in html
        assert colour not in html


@pytest.mark.parametrize("dark", [False, True])
def test_legend_text(dark: bool) -> None:
    from mcp_coder.hub.ui.legend import legend_html

    html = legend_html(dark=dark)
    for text in (
        "Yellow",
        "Red",
        "Dark red",
        "all sub-issues closed",
        "behind base",
        "99f",
        "Grey",
        "! = hover for the reason",
        "(d/t)",
    ):
        assert text in html
    assert "The reasons are" not in html
    assert "Underlined" not in html


def _jenkins_cell(status: str, waiting: bool = False) -> JenkinsCell:
    return JenkinsCell(
        number=412,
        status=status,
        url="https://jenkins/job/x/412/",
        waiting=waiting,
        running_minutes=0 if status == "running" else None,
        step="implement",
        start=NOW,
        duration_ms=None if status == "running" else 300_000,
        label="repo - #5 - implement",
    )


JENKINS_STATE_CELLS: dict[str, JenkinsCell] = {
    "waiting": _jenkins_cell("running", waiting=True),
    "running": _jenkins_cell("running"),
    "success": _jenkins_cell("success"),
    "failed": _jenkins_cell("failure"),
}
"""A build cell in each state the legend names."""


def test_legend_jenkins_cells_match_what_the_column_paints() -> None:
    from mcp_coder.hub.ui.legend import JENKINS_CELLS

    assert [state for state, _ in JENKINS_CELLS] == list(JENKINS_STATE_CELLS)
    for state, colour in JENKINS_CELLS:
        row = make_row(cells=CellMap({JENKINS_CELL.name: JENKINS_STATE_CELLS[state]}))
        assert JENKINS_COLUMN.background is not None
        assert JENKINS_COLUMN.background(row) == colour, state


def test_legend_uses_the_grey_text_colour() -> None:
    from mcp_coder.hub.ui.legend import legend_html
    from mcp_coder.hub.ui.tree_model import GREY

    assert GREY.name() in legend_html(dark=False)


def test_show_legend_dialog_without_parent(qtbot: Any) -> None:
    from PySide6.QtWidgets import QTextBrowser

    from mcp_coder.hub.ui.legend import show_legend_dialog

    del qtbot
    dialog = show_legend_dialog(None)
    try:
        assert dialog.isVisible()
        assert dialog.windowTitle() == "Legend"
        assert not dialog.isModal()
        browser = dialog.findChild(QTextBrowser)
        assert browser is not None
        assert "Dark red" in browser.toPlainText()
    finally:
        dialog.close()
