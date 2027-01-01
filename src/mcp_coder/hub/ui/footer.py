"""The hub footer: one status-bar widget with a left, centre and right zone.

Labels are keyed by ``FooterItem.id`` and updated in place, so a snapshot
does not rebuild the footer. A red message slot at the start of the left zone
shows a failed action or a refusal; while it shows, ``last_fetch`` is hidden.
Its red has a light and a dark variant, re-picked on every ``update_items``.
A neutral busy slot right after it shows a running manual refresh.
A left click on an item with an ``action`` emits ``FooterBar.action_clicked``.
"""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QEnterEvent, QMouseEvent
from PySide6.QtWidgets import QHBoxLayout, QLabel, QToolTip, QWidget

from ..core.model import Attention, FooterItem, FooterZone
from .theme import background, is_dark
from .tree_model import ATTENTION_COLOURS

__all__ = ["DARK_MESSAGE_STYLE", "MESSAGE_STYLE", "FooterBar"]

MESSAGE_STYLE = "color: #c00000;"
"""Style of the message slot in light."""
DARK_MESSAGE_STYLE = "color: #ff6b6b;"
"""Style of the message slot in dark."""
_LAST_FETCH = "last_fetch"
"""Footer item the message replaces while it shows."""
_ZONES: tuple[FooterZone, ...] = ("left", "centre", "right")
_SPACING = 12
"""Gap between labels within a zone, in pixels."""


def _style(item: FooterItem, dark: bool) -> str:
    """Return the label stylesheet of ``item``: its attention background.

    ``dark`` picks the dark replacement of the attention tint. The class selector
    keeps the tint off the label's tooltip, which a sheet without a selector
    would also colour; ``QLabel`` would not do, as the tooltip is one too.
    """
    if item.attention == Attention.NONE:
        return ""
    colour = background(ATTENTION_COLOURS[item.attention], dark)
    return f"_FooterLabel {{ background-color: {colour.name()}; }}"


def _message_style(dark: bool) -> str:
    """Return the message slot stylesheet for a dark or light palette."""
    return DARK_MESSAGE_STYLE if dark else MESSAGE_STYLE


class _FooterLabel(QLabel):
    """A footer item label; a left click emits ``clicked`` when it has an action."""

    clicked = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.action: str | None = None

    def mousePressEvent(  # pylint: disable=invalid-name  # Qt override
        self, event: QMouseEvent
    ) -> None:
        """Emit ``clicked(action)`` on a left click, then let ``QLabel`` handle it."""
        if self.action and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.action)
        super().mousePressEvent(event)

    def enterEvent(  # pylint: disable=invalid-name  # Qt override
        self, event: QEnterEvent
    ) -> None:
        """Show the tooltip at once, without Qt's hover delay."""
        if self.toolTip():
            QToolTip.showText(event.globalPosition().toPoint(), self.toolTip(), self)
        super().enterEvent(event)


class FooterBar(QWidget):
    """Three footer zones; one ``QLabel`` per footer item id, updated in place.

    ``action_clicked`` carries the action id of a clicked item.
    """

    action_clicked = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.labels: dict[str, _FooterLabel] = {}
        self._present: set[str] = set()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._zones: dict[FooterZone, QHBoxLayout] = {}
        for index, zone in enumerate(_ZONES):
            if index:
                layout.addStretch(1)
            zone_layout = QHBoxLayout()
            zone_layout.setSpacing(_SPACING)
            layout.addLayout(zone_layout)
            self._zones[zone] = zone_layout
        self.message = QLabel(self)
        self.message.setStyleSheet(_message_style(is_dark(self.palette())))
        self.message.hide()
        self._zones["left"].addWidget(self.message)
        self.busy = QLabel(self)
        self.busy.hide()
        self._zones["left"].addWidget(self.busy)
        self._message_timer = QTimer(self)
        self._message_timer.setSingleShot(True)
        # pylint: disable-next=no-member  # inherited Qt signal
        self._message_timer.timeout.connect(self.clear_message)

    def update_items(self, items: Sequence[FooterItem]) -> None:
        """Show ``items`` in their zones, in order; hide labels of missing ids."""
        positions = dict.fromkeys(_ZONES, 0)
        # The message and busy slots keep the first two places of the left zone.
        positions["left"] = 2
        dark = is_dark(self.palette())
        message_style = _message_style(dark)
        if self.message.styleSheet() != message_style:
            self.message.setStyleSheet(message_style)
        seen: set[str] = set()
        for item in items:
            label = self.labels.get(item.id)
            if label is None:
                label = _FooterLabel(self)
                label.clicked.connect(self.action_clicked)
                self.labels[item.id] = label
            if label.action != item.action:
                label.action = item.action
                if item.action:
                    label.setCursor(Qt.CursorShape.PointingHandCursor)
                else:
                    label.unsetCursor()
            self._place(label, item.zone, positions[item.zone])
            positions[item.zone] += 1
            if label.text() != item.text:
                label.setText(item.text)
            tooltip = item.tooltip or ""
            if label.toolTip() != tooltip:
                label.setToolTip(tooltip)
            style = _style(item, dark)
            if label.styleSheet() != style:
                label.setStyleSheet(style)
            seen.add(item.id)
        self._present = seen
        for item_id, label in self.labels.items():
            label.setVisible(self._shown(item_id))

    def _place(self, label: QLabel, zone: FooterZone, index: int) -> None:
        """Move ``label`` to ``index`` of ``zone`` unless it is already there."""
        zone_layout = self._zones[zone]
        if zone_layout.indexOf(label) == index:
            return
        for other in self._zones.values():
            other.removeWidget(label)
        zone_layout.insertWidget(index, label)

    def _shown(self, item_id: str) -> bool:
        """Return whether the label of ``item_id`` should be visible now."""
        if item_id not in self._present:
            return False
        return not (item_id == _LAST_FETCH and self.message.isVisibleTo(self))

    def show_message(self, text: str, timeout_ms: int = 10_000) -> None:
        """Show ``text`` in red in place of ``last_fetch`` for ``timeout_ms``.

        A new message replaces the current one and restarts the timeout; an
        empty ``text`` clears the slot.
        """
        if not text:
            self.clear_message()
            return
        self.message.setText(text)
        self.message.show()
        self._refresh_last_fetch()
        self._message_timer.start(timeout_ms)

    def clear_message(self) -> None:
        """Empty and hide the message slot; ``last_fetch`` shows again."""
        self._message_timer.stop()
        self.message.clear()
        self.message.hide()
        self._refresh_last_fetch()

    def set_busy(self, text: str) -> None:
        """Show ``text`` in the neutral busy slot; an empty text hides it."""
        self.busy.setText(text)
        self.busy.setVisible(bool(text))

    def _refresh_last_fetch(self) -> None:
        label = self.labels.get(_LAST_FETCH)
        if label is not None:
            label.setVisible(self._shown(_LAST_FETCH))
