"""Excel-like value filter popup of one column.

The popup lists the column's distinct values over the snapshot's scope rows,
each with its row count, ``""`` shown as "(Blanks)" and listed last. Unchecked
values are the column's *excluded* values; OK applies them, Clear removes the
column's filter, Cancel leaves it unchanged.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from collections.abc import Set as AbstractSet
from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialogButtonBox,
    QFrame,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core.columns.base import ColumnSpec
from ..core.filters import (
    COLUMN_FILTERS_KEY,
    clean_column_filters,
    distinct_values,
)
from .base import HubEngineLike

if TYPE_CHECKING:
    from .main_window import HubMainWindow

__all__ = ["BLANKS", "VALUE_ROLE", "FilterPopup", "show_filter_popup"]

BLANKS = "(Blanks)"
"""Label of the no-value entry ``""``."""

VALUE_ROLE: int = Qt.ItemDataRole.UserRole + 1
"""Role returning the item's filter value (``""`` for "(Blanks)")."""


def _sort_key(value: str) -> tuple[bool, str]:
    return (value == "", value.casefold())


class FilterPopup(QFrame):
    """Excel-like value filter of one column: search, (Select all), values, OK / Cancel / Clear."""

    def __init__(
        self,
        counts: Mapping[str, int],
        excluded: AbstractSet[str],
        on_apply: Callable[[tuple[str, ...]], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Popup)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self._counts = dict(counts)
        self._excluded = frozenset(excluded)
        self._on_apply = on_apply

        self.search = QLineEdit(self)
        self.search.setPlaceholderText("Search")
        self.select_all = QCheckBox("(Select all)", self)
        self.select_all.setTristate(True)
        self.values = QListWidget(self)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        self.clear_button = self.buttons.addButton(
            "Clear", QDialogButtonBox.ButtonRole.ResetRole
        )

        layout = QVBoxLayout(self)
        layout.addWidget(self.search)
        layout.addWidget(self.select_all)
        layout.addWidget(self.values)
        layout.addWidget(self.buttons)

        for value in sorted(self._counts, key=_sort_key):
            label = BLANKS if value == "" else value
            item = QListWidgetItem(f"{label} ({self._counts[value]})", self.values)
            item.setData(VALUE_ROLE, value)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                Qt.CheckState.Unchecked
                if value in self._excluded
                else Qt.CheckState.Checked
            )
        self._sync_select_all()

        # pylint: disable=no-member  # Qt signals
        self.search.textChanged.connect(self._on_search)
        self.select_all.clicked.connect(self._on_select_all)
        self.values.itemChanged.connect(self._sync_select_all)
        self.buttons.accepted.connect(self._on_ok)
        self.buttons.rejected.connect(self.close)
        self.clear_button.clicked.connect(self._on_clear)
        # pylint: enable=no-member

    def _items(self) -> list[QListWidgetItem]:
        return [self.values.item(row) for row in range(self.values.count())]

    def _visible(self) -> list[QListWidgetItem]:
        return [item for item in self._items() if not item.isHidden()]

    def _on_search(self, text: str) -> None:
        needle = text.casefold()
        for item in self._items():
            value = str(item.data(VALUE_ROLE))
            label = BLANKS if value == "" else value
            item.setHidden(needle not in label.casefold())
        self._sync_select_all()

    def _on_select_all(self) -> None:
        visible = self._visible()
        all_checked = all(i.checkState() == Qt.CheckState.Checked for i in visible)
        target = Qt.CheckState.Unchecked if all_checked else Qt.CheckState.Checked
        self.values.blockSignals(True)
        try:
            for item in visible:
                item.setCheckState(target)
        finally:
            self.values.blockSignals(False)
        self._sync_select_all()

    def _sync_select_all(self, *_args: object) -> None:
        states = [item.checkState() for item in self._visible()]
        if states and all(s == Qt.CheckState.Checked for s in states):
            state = Qt.CheckState.Checked
        elif not any(s == Qt.CheckState.Checked for s in states):
            state = Qt.CheckState.Unchecked
        else:
            state = Qt.CheckState.PartiallyChecked
        self.select_all.setCheckState(state)

    def _on_ok(self) -> None:
        unchecked = {
            str(item.data(VALUE_ROLE))
            for item in self._items()
            if item.checkState() != Qt.CheckState.Checked
        }
        # Excluded values not listed right now (no row has them) stay excluded.
        kept = self._excluded - set(self._counts)
        self._on_apply(tuple(sorted(unchecked | kept)))
        self.close()

    def _on_clear(self) -> None:
        self._on_apply(())
        self.close()


def show_filter_popup(
    window: HubMainWindow, engine: HubEngineLike, spec: ColumnSpec, pos: QPoint
) -> FilterPopup:
    """Open the popup of ``spec`` at global ``pos`` over the window's current snapshot.

    Returns:
        The shown popup, a child of ``window``.
    """
    snapshot = window.model.snapshot
    rows = snapshot.scope_rows if snapshot is not None else ()
    filters = snapshot.column_filters if snapshot is not None else {}
    counts = distinct_values(rows, spec)

    def on_apply(excluded: tuple[str, ...]) -> None:
        # The other columns come from the store, not the snapshot: a re-publish
        # still pending (Clear all, another column's OK) must not be undone.
        stored = clean_column_filters(engine.settings.get(COLUMN_FILTERS_KEY, {}))
        mapping = {k: v for k, v in stored.items() if k != spec.id}
        if excluded:
            mapping[spec.id] = excluded
        engine.set_column_filters(mapping)

    # The parent keeps the popup alive; the Popup flag keeps it a separate window.
    popup = FilterPopup(counts, set(filters.get(spec.id, ())), on_apply, parent=window)
    popup.move(pos)
    popup.show()
    return popup
