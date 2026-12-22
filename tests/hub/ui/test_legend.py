"""Help → Legend: the HTML builder and the dialog."""

from __future__ import annotations

from collections import Counter
from html import escape as html_escape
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
from mcp_coder.hub.core.legend import SYMBOLS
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
        "no status label",
        "behind base",
        "PR row without issue: conflict, CI failing, alerts, review feedback",
        "99f",
        "Grey",
        "keep an eye on it",
        "The bot is fixing something",
    ):
        assert text in html
    assert "automation handles it" not in html
    assert "session folder missing" not in html
    assert "The reasons are" not in html
    assert "Underlined" not in html
    assert "Tasks column" not in html


@pytest.mark.parametrize("dark", [False, True])
def test_symbols_section_counts_each_glyph(dark: bool) -> None:
    from mcp_coder.hub.ui.legend import SYMBOLS_HEADING, legend_html

    html = legend_html(dark=dark)
    assert html.count(SYMBOLS_HEADING) == 1
    section = html.split(SYMBOLS_HEADING, 1)[1]
    expected = Counter(entry.glyph for entry in SYMBOLS)
    for glyph, count in expected.items():
        assert section.count(html_escape(glyph.strip())) == count, glyph


def test_symbols_section_is_last_and_numbered() -> None:
    from mcp_coder.hub.ui.legend import SYMBOLS_HEADING, legend_html

    html = legend_html(dark=False)
    assert html.count(SYMBOLS_HEADING) == 1
    section = html.split(SYMBOLS_HEADING, 1)[1]
    assert section.endswith("</ol>")
    assert section.count("<li>") == len(SYMBOLS)
    for entry in SYMBOLS:
        assert html_escape(entry.column.header) in section, entry.column.header


def _footer_section(html: str) -> str:
    from mcp_coder.hub.ui.legend import FOOTER_HEADING, STATUSES_HEADING

    assert html.count(FOOTER_HEADING) == 1
    start = html.index(FOOTER_HEADING)
    end = html.index(STATUSES_HEADING)
    assert start < end
    return html[start:end]


def test_footer_section_sits_after_jenkins_rows_and_before_statuses() -> None:
    from mcp_coder.hub.ui.legend import FOOTER_HEADING, SYMBOLS_HEADING, legend_html

    html = legend_html(dark=False)
    assert html.rindex("Jenkins cell: build failed") < html.index(FOOTER_HEADING)
    assert html.index(FOOTER_HEADING) < html.index(SYMBOLS_HEADING)
    section = html.split(SYMBOLS_HEADING, 1)[1]
    assert FOOTER_HEADING not in section


@pytest.mark.parametrize("dark", [False, True])
def test_footer_section_explains_the_alerts_item(dark: bool) -> None:
    from mcp_coder.hub.ui.legend import legend_html

    section = _footer_section(legend_html(dark=dark))
    assert "🛡 N alerts in M repos" in section
    assert "critical or high" in section
    assert "only lower severities" in section
    assert "Security alerts list" in section


def test_footer_section_swatches_follow_the_theme() -> None:
    from mcp_coder.hub.core.model import Attention
    from mcp_coder.hub.ui.legend import legend_html
    from mcp_coder.hub.ui.theme import DARK_BACKGROUNDS
    from mcp_coder.hub.ui.tree_model import ATTENTION_LEVELS

    light = _footer_section(legend_html(dark=False))
    dark = _footer_section(legend_html(dark=True))
    assert light != dark
    for level in (Attention.RED, Attention.YELLOW):
        tint = ATTENTION_LEVELS[level].tint
        assert f'bgcolor="{tint}"' in light
        assert f'bgcolor="{DARK_BACKGROUNDS[tint]}"' in dark
        assert tint not in dark


def _statuses_section(html: str) -> str:
    from mcp_coder.hub.ui.legend import STATUSES_HEADING, SYMBOLS_HEADING

    assert html.count(STATUSES_HEADING) == 1
    start = html.index(STATUSES_HEADING)
    end = html.index(SYMBOLS_HEADING)
    assert start < end
    return html[start:end]


@pytest.mark.parametrize("dark", [False, True])
def test_statuses_section_lists_every_label_in_flow_order(dark: bool) -> None:
    from mcp_coder.config.label_config import load_label_catalogue
    from mcp_coder.hub.core.legend import actor_text, statuses_in_flow_order
    from mcp_coder.hub.ui.legend import legend_html

    section = _statuses_section(legend_html(dark=dark))
    catalogue = load_label_catalogue()
    position = 0
    for info in statuses_in_flow_order(catalogue):
        code = f"<code>{html_escape(info.name.removeprefix('status-'))}</code>"
        found = section.find(code, position)
        assert found > position, info.name
        position = found
        row = section[found : section.index("</tr>", found)]
        assert html_escape(info.description) in row, info.name
        if actor_text(info):
            assert html_escape(actor_text(info)) in row, info.name
    for spec in catalogue.ignore_specs.values():
        assert f"<code>{html_escape(spec.name)}</code>" in section, spec.name
        assert html_escape(spec.description) in section, spec.name


def _status_row(section: str, name: str) -> str:
    start = section.index(f"<code>{html_escape(name.removeprefix('status-'))}</code>")
    return section[start : section.index("</tr>", start)]


@pytest.mark.parametrize("dark", [False, True])
def test_statuses_section_row_colour_cells(dark: bool) -> None:
    from mcp_coder.hub.ui.legend import legend_html

    section = _statuses_section(legend_html(dark=dark))
    assert _status_row(section, "status-91:pr-review-comments").endswith(">red</td>")
    assert _status_row(section, "status-99f:merge-failed").endswith(">dark red</td>")
    assert _status_row(section, "status-01:created").endswith("<td>none</td>")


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


def test_legend_dialog_follows_the_hub_zoom(qtbot: Any) -> None:
    from PySide6.QtWidgets import QApplication, QTextBrowser, QWidget

    from mcp_coder.hub.ui.legend import show_legend_dialog
    from mcp_coder.hub.ui.zoom import ZoomController

    parent = QWidget()
    qtbot.addWidget(parent)
    zoom = ZoomController(parent)
    zoom.announce(1.5)
    base = QApplication.font().pointSizeF()

    dialog = show_legend_dialog(parent)
    try:
        browser = dialog.findChild(QTextBrowser)
        assert dialog.font().pointSizeF() == pytest.approx(base * 1.5)
        assert browser.font().pointSizeF() == pytest.approx(base * 1.5)

        zoom.announce(1.0)

        assert dialog.font().pointSizeF() == pytest.approx(base)
        assert browser.font().pointSizeF() == pytest.approx(base)
    finally:
        dialog.close()
