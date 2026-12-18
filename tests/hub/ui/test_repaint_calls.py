"""Python calls per repaint of a fixed 17-row tree; counts calls, times nothing.

Every Qt -> Python call takes the GIL, so while a ``hub-*`` worker holds it
each call can wait up to one switch interval. Before the model and delegate
changes of #1849, one repaint of 17 rows made about 2,567 ``data`` + 255
``index`` + 238 ``paint`` + 85 ``parent`` calls, plus one ``flags`` per
painted cell and the ``rowCount`` / ``columnCount`` calls of ``hasIndex``.
Now it makes one ``multiData`` per cell, one ``paint`` + ``data`` per chip,
link or "!" cell, and no ``flags``, ``rowCount`` or ``columnCount`` per index:
about 750 calls.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from typing import Any

import pytest

from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.groups import leaf
from mcp_coder.hub.core.model import Attention, GroupNode, RowView
from tests.hub.builders import (
    DEFAULT_REPO,
    make_catalogue,
    make_row,
    make_snapshot,
)

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

ORDERED_COLUMNS = sorted(COLUMNS, key=lambda c: c.order)

_MODEL_VIRTUALS = (
    "data",
    "multiData",
    "index",
    "parent",
    "rowCount",
    "columnCount",
    "headerData",
    "flags",
    "hasChildren",
    "sibling",
)
"""Qt virtuals of ``QAbstractItemModel`` a Python model may override."""

_DELEGATE_VIRTUALS = (
    "paint",
    "sizeHint",
    "helpEvent",
    "eventFilter",
    "initStyleOption",
)
"""Qt virtuals of ``QStyledItemDelegate`` a Python delegate may override."""

_BOUNDS: dict[str, int] = {
    "HubTreeModel.data": 106,
    "HubTreeModel.multiData": 298,
    "HubTreeModel.index": 319,
    "HubTreeModel.parent": 110,
    "HubTreeModel.rowCount": 4,
    "HubTreeModel.columnCount": 0,
    "HubTreeModel.headerData": 0,
    "RowHeightDelegate.sizeHint": 0,
    "CellDelegate.paint": 106,
    "CellDelegate.helpEvent": 0,
    "CellDelegate.eventFilter": 0,
}
"""Upper bound per wrapped method: the measured count plus about 25 %.

Measured: 85 ``data``, 238 ``multiData``, 255 ``index``, 88 ``parent``,
3 ``rowCount``, 85 ``paint``, none of the others.
"""

_TOTAL_BOUND = 1_200
"""Upper bound of the sum over every wrapped method."""

_PAINTED_ROWS = 17


def _row(number: int, **overrides: Any) -> RowView:
    return make_row(
        key=(DEFAULT_REPO, number),
        title=f"Issue {number}",
        url=f"https://github.com/{DEFAULT_REPO}/issues/{number}",
        **overrides,
    )


def _rows() -> list[RowView]:
    """Return 16 rows: every third with a status chip, every fourth marked red."""
    status = make_catalogue().status("status-04:plan-review")
    rows = []
    for number in range(1, 17):
        overrides: dict[str, Any] = {}
        if number % 3 == 0:
            overrides["status"] = status
        if number % 4 == 0:
            overrides["attention"] = Attention.RED
            overrides["attention_reasons"] = ("CI failed",)
        rows.append(_row(number, **overrides))
    return rows


def _groups(rows: list[RowView]) -> tuple[GroupNode, ...]:
    """Return 13 leaves and one label-only group of 3 rows: 17 tree rows."""
    group = GroupNode(
        key=("label:review", 0),
        label="Review",
        row=None,
        children=[leaf(row) for row in rows[13:]],
        summary=None,
    )
    return (*(leaf(row) for row in rows[:13]), group)


def _wrap(
    monkeypatch: pytest.MonkeyPatch,
    cls: type,
    names: tuple[str, ...],
    counts: Counter[str],
) -> set[str]:
    """Count calls of every name ``cls`` itself overrides.

    An inherited C++ method stays unwrapped: a wrapper would add a crossing
    that does not exist.

    Returns:
        The wrapped methods as ``Class.name``.
    """
    wrapped: set[str] = set()
    for name in names:
        original = vars(cls).get(name)
        if original is None:
            continue
        key = f"{cls.__name__}.{name}"
        method: Callable[..., Any] = original

        def wrapper(
            self: Any,
            *args: Any,
            _key: str = key,
            _original: Callable[..., Any] = method,
        ) -> Any:
            counts[_key] += 1
            return _original(self, *args)

        monkeypatch.setattr(cls, name, wrapper)
        wrapped.add(key)
    return wrapped


def _counters(monkeypatch: pytest.MonkeyPatch) -> tuple[Counter[str], set[str]]:
    """Wrap the Python overrides of the model and both delegates.

    Returns:
        The call counter and the wrapped methods.
    """
    from mcp_coder.hub.ui.delegate import CellDelegate, RowHeightDelegate
    from mcp_coder.hub.ui.tree_model import HubTreeModel

    counts: Counter[str] = Counter()
    wrapped = _wrap(monkeypatch, HubTreeModel, _MODEL_VIRTUALS, counts)
    wrapped |= _wrap(monkeypatch, RowHeightDelegate, _DELEGATE_VIRTUALS, counts)
    wrapped |= _wrap(monkeypatch, CellDelegate, _DELEGATE_VIRTUALS, counts)
    return counts, wrapped


def _painted_rows(view: Any) -> int:
    """Return the tree rows from the first one down, the group's children included."""
    rows = 0
    index = view.model().index(0, 0)
    while index.isValid():
        assert view.viewport().rect().intersects(view.visualRect(index))
        rows += 1
        index = view.indexBelow(index)
    return rows


def _view(qtbot: Any) -> Any:
    from PySide6.QtWidgets import QApplication, QTreeView

    from mcp_coder.hub.ui.delegate import install_delegates
    from mcp_coder.hub.ui.tree_model import HubTreeModel

    rows = _rows()
    model = HubTreeModel(ORDERED_COLUMNS)
    model.apply_snapshot(make_snapshot(rows=rows, groups=_groups(rows)))
    view = QTreeView()
    qtbot.addWidget(view)
    view.setUniformRowHeights(True)
    view.setModel(model)
    install_delegates(view, ORDERED_COLUMNS)
    view.expandAll()
    view.resize(view.header().length() + 50, 1000)
    view.show()
    qtbot.waitExposed(view)
    QApplication.processEvents()
    return view


def test_model_no_longer_overrides_flags() -> None:
    from mcp_coder.hub.ui.tree_model import HubTreeModel

    assert "flags" not in vars(HubTreeModel)


def test_repaint_stays_within_the_python_call_budget(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    counts, wrapped = _counters(monkeypatch)
    # A new Python override needs its own bound.
    assert wrapped == set(_BOUNDS)
    view = _view(qtbot)
    assert _painted_rows(view) == _PAINTED_ROWS
    counts.clear()

    # The header is a separate widget: this repaints the cells only.
    view.viewport().repaint()

    measured = dict(counts)
    for name in wrapped:
        assert measured.get(name, 0) <= _BOUNDS[name], (name, measured)
    assert sum(measured.values()) <= _TOTAL_BOUND, measured
    assert measured.get("CellDelegate.paint", 0) > 0, measured
