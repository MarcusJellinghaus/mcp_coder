"""Help → Legend: colour swatches, examples and symbols in a non-modal dialog.

``legend_html`` is a pure builder; its swatches go through ``theme.background``,
the mapping the tree uses, so they match the rows in both themes. The numbered
Symbols section renders ``hub.core.legend.SYMBOLS``.
"""

from __future__ import annotations

import html

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..core.columns.jenkins import FAILED_BG, RUNNING_BG, SUCCESS_BG, WAITING_BG
from ..core.legend import SYMBOLS
from ..core.model import Attention
from .keep_alive import keep_until_finished
from .theme import background, is_dark
from .tree_model import ATTENTION_LEVELS, GREY

__all__ = ["legend_html", "show_legend_dialog"]

LEVEL_SENTENCES: dict[Attention, str] = {
    Attention.YELLOW: (
        "keep an eye on it. The bot is fixing something, or something small"
        " needs a look (e.g. nobody assigned, untrusted issue body, sessions"
        " unknown)"
    ),
    Attention.RED: "needs you, a process exists",
    Attention.DARK_RED: "nothing covers it, look",
}
"""What each attention level means for the reader."""

LEVEL_EXAMPLES: dict[Attention, str] = {
    Attention.YELLOW: (
        'status 71/72/81/82; nobody assigned; session folder missing; "all'
        ' sub-issues closed"'
    ),
    Attention.RED: (
        "failed steps (03f/06f/09f/14f/17f, 73/74/83/84); status-91 review"
        ' comments; review feedback not yet escalated; "PR #N: behind base"'
    ),
    Attention.DARK_RED: (
        '99f merge failed; two or unknown status labels; "status-10 but branch'
        ' not_found / ambiguous"; untrusted author; Jenkins/label mismatch;'
        " two sessions on one issue"
    ),
}
"""Typical reasons per attention level."""

GREY_TEXT = "dimmed by the view mode, or data that is out of date"
"""Meaning of grey text."""

JENKINS_CELLS: tuple[tuple[str, str], ...] = (
    ("waiting", WAITING_BG),
    ("running", RUNNING_BG),
    ("success", SUCCESS_BG),
    ("failed", FAILED_BG),
)
"""Jenkins cell state and its light background."""

SYMBOLS_HEADING = "<h3>Symbols</h3>"
"""Heading of the numbered symbol list; the last section of the legend."""

_LEVEL_ORDER = (Attention.YELLOW, Attention.RED, Attention.DARK_RED)


def _swatch(hex_colour: str, dark: bool) -> str:
    """Return the ``bgcolor`` value of a swatch: the tree's background in that theme."""
    return background(QColor(hex_colour), dark).name()


def _row(colour: str, label: str, text: str) -> str:
    """Return one table row: a swatch cell holding ``label``, then ``text``.

    ``label`` and ``text`` are HTML already escaped by the caller.
    """
    return f'<tr><td bgcolor="{colour}" width="110">{label}</td><td>{text}</td></tr>'


def _symbols_html() -> str:
    """Return the Symbols heading and an ``<ol>`` of ``SYMBOLS``, one item per entry.

    ``QTextBrowser`` numbers the items itself; they carry no colours, so the
    list follows the light / dark theme.
    """
    items = "".join(
        f"<li><b>{html.escape(entry.glyph)}</b>"
        f" ({html.escape(entry.column.header)}): {html.escape(entry.meaning)}</li>"
        for entry in SYMBOLS
    )
    return f"{SYMBOLS_HEADING}<ol>{items}</ol>"


def legend_html(dark: bool) -> str:
    """Return the legend as HTML; swatches use the dark backgrounds when ``dark``.

    Returns:
        A heading, a table of attention levels, grey text and Jenkins cells,
        then the numbered Symbols list.
    """
    rows: list[str] = []
    for level in _LEVEL_ORDER:
        entry = ATTENTION_LEVELS[level]
        text = (
            f"<b>{html.escape(LEVEL_SENTENCES[level])}</b><br>"
            f"e.g. {html.escape(LEVEL_EXAMPLES[level])}"
        )
        rows.append(_row(_swatch(entry.tint, dark), html.escape(entry.name), text))
    rows.append(
        f'<tr><td width="110"><font color="{GREY.name()}">Grey text</font></td>'
        f"<td>{html.escape(GREY_TEXT)}</td></tr>"
    )
    for state, hex_colour in JENKINS_CELLS:
        rows.append(
            _row(
                _swatch(hex_colour, dark),
                html.escape(f"Jenkins {state}"),
                html.escape(f"Jenkins cell: build {state}"),
            )
        )
    return (
        "<h3>Row colour = attention</h3>"
        '<table cellspacing="2" cellpadding="6">'
        + "".join(rows)
        + "</table>"
        + _symbols_html()
    )


def show_legend_dialog(parent: QWidget | None) -> QDialog:
    """Show the legend in a non-modal dialog that deletes itself when closed.

    Without a parent, a module-level reference keeps it alive until it finishes.

    Returns:
        The shown dialog.
    """
    dialog = QDialog(parent)
    dialog.setWindowTitle("Legend")
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.setModal(False)
    browser = QTextBrowser(dialog)
    browser.setOpenLinks(False)
    browser.setHtml(legend_html(is_dark(dialog.palette())))
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, dialog)
    buttons.rejected.connect(dialog.reject)  # pylint: disable=no-member
    layout = QVBoxLayout(dialog)
    layout.addWidget(browser)
    layout.addWidget(buttons)
    dialog.resize(640, 520)
    if parent is None:
        keep_until_finished(dialog)
    dialog.show()
    return dialog
