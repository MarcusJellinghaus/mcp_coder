"""Help → Legend: colour swatches, examples and symbols in a non-modal dialog.

``legend_html`` is a pure builder; its swatches go through ``theme.background``,
the mapping the tree uses, so they match the rows in both themes. The Footer
section explains the security alerts item's colours. The Statuses
section lists every workflow and ignore label of ``labels.json`` in flow order.
The numbered Symbols section renders ``hub.core.legend.SYMBOLS``.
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

from mcp_coder.config.label_config import load_label_catalogue

from ..core.assess.attention import LEVELS
from ..core.columns.jenkins import FAILED_BG, RUNNING_BG, SUCCESS_BG, WAITING_BG
from ..core.legend import SYMBOLS, actor_text, statuses_in_flow_order
from ..core.model import Attention
from .keep_alive import keep_until_finished
from .theme import background, is_dark
from .tree_model import ATTENTION_LEVELS, GREY
from .zoom import follow_zoom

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
        'status 71/72/81/82; nobody assigned; no status label; "all sub-issues closed"'
    ),
    Attention.RED: (
        "failed steps (03f/06f/09f/11f/14f/17f, 73/74/83/84); status-91 review"
        ' comments; review feedback not yet escalated; "PR #N: behind base";'
        " PR row without issue: conflict, CI failing, alerts, review feedback"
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

FOOTER_HEADING = "<h3>Footer</h3>"
"""Heading of the footer item colours; between the row colours and Statuses."""

FOOTER_ALERT_LEVELS: dict[Attention, str] = {
    Attention.RED: (
        "🛡 N alerts in M repos: a critical or high alert, or a leaked secret,"
        " is open in a shown repo"
    ),
    Attention.YELLOW: "🛡 N alerts in M repos: only lower severities are open",
}
"""Meaning of each colour of the security alerts footer item."""

FOOTER_CLICK_TEXT = "Clicking the security alerts item opens the Security alerts list."
"""How the footer item is used."""

STATUSES_HEADING = "<h3>Statuses</h3>"
"""Heading of the workflow and ignore label table; just before Symbols."""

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


def _chip_cell(color: str) -> str:
    """Return a small cell in the raw label colour, as the Status column's chip."""
    return f'<td bgcolor="#{html.escape(color)}" width="16">&nbsp;</td>'


def _row_colour_cell(attention: str | None, dark: bool) -> str:
    """Return the cell naming the row colour a status gives, on its swatch.

    ``attention`` is a ``labels.json`` level (``"yellow"``, ``"red"``,
    ``"dark_red"``); ``None`` gives a plain "none" cell.
    """
    if attention is None:
        return "<td>none</td>"
    entry = ATTENTION_LEVELS[LEVELS[attention]]
    return (
        f'<td bgcolor="{_swatch(entry.tint, dark)}">'
        f"{html.escape(entry.name.lower())}</td>"
    )


def _footer_html(dark: bool) -> str:
    """Return the Footer heading and a table of the security alerts item's colours."""
    rows = "".join(
        _row(
            _swatch(ATTENTION_LEVELS[level].tint, dark),
            html.escape(ATTENTION_LEVELS[level].name),
            html.escape(text),
        )
        for level, text in FOOTER_ALERT_LEVELS.items()
    )
    return (
        FOOTER_HEADING
        + '<table cellspacing="2" cellpadding="6">'
        + rows
        + "</table>"
        + f"<p>{html.escape(FOOTER_CLICK_TEXT)}</p>"
    )


def _statuses_html(dark: bool) -> str:
    """Return the Statuses heading and a table of the bundled ``labels.json``.

    One row per workflow label in flow order: chip, short name, description,
    who acts and row colour; then the ignore labels with chip, name and
    description.
    """
    catalogue = load_label_catalogue()
    rows: list[str] = []
    for info in statuses_in_flow_order(catalogue):
        rows.append(
            "<tr>"
            + _chip_cell(info.color)
            + f"<td><code>{html.escape(info.name.removeprefix('status-'))}</code></td>"
            + f"<td>{html.escape(info.description)}</td>"
            + f"<td>{html.escape(actor_text(info))}</td>"
            + _row_colour_cell(info.attention, dark)
            + "</tr>"
        )
    rows.append('<tr><td colspan="5"><b>Ignore labels</b></td></tr>')
    for spec in catalogue.ignore_specs.values():
        rows.append(
            "<tr>"
            + _chip_cell(spec.color)
            + f"<td><code>{html.escape(spec.name)}</code></td>"
            + f'<td colspan="3">{html.escape(spec.description)}</td>'
            + "</tr>"
        )
    return (
        STATUSES_HEADING
        + '<table cellspacing="2" cellpadding="4">'
        + "".join(rows)
        + "</table>"
    )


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
        the Footer colours, the Statuses table, then the numbered Symbols list.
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
        + _footer_html(dark)
        + _statuses_html(dark)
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
    follow_zoom(dialog)
    if parent is None:
        keep_until_finished(dialog)
    dialog.show()
    return dialog
