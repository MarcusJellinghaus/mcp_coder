"""HubTreeModel roles: background, foreground, tooltips, busy text, header legend."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.model import (
    Attention,
    CellMap,
    GroupNode,
    HubSnapshot,
    RowView,
)
from tests.hub.builders import DEFAULT_REPO, make_catalogue, make_row, make_snapshot

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

ORDERED_COLUMNS = sorted(COLUMNS, key=lambda c: c.order)
COL = {c.id: i for i, c in enumerate(ORDERED_COLUMNS)}
STATUS = make_catalogue().status("status-04:plan-review")


def _row(number: int = 1, **overrides: Any) -> RowView:
    return make_row(
        key=(DEFAULT_REPO, number),
        title=f"Issue {number}",
        url=f"https://github.com/{DEFAULT_REPO}/issues/{number}",
        **overrides,
    )


def _model(*rows: RowView) -> Any:
    from mcp_coder.hub.ui.tree_model import HubTreeModel

    model = HubTreeModel(ORDERED_COLUMNS)
    model.apply_snapshot(make_snapshot(rows=rows))
    return model


def _data(model: Any, column: str, role: Any, row: int = 0) -> Any:
    return model.data(model.index(row, COL[column]), role)


def test_status_colour_is_a_chip_and_the_tint_spans_the_row(
    qtmodeltester: Any,
) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor

    from mcp_coder.hub.ui.tree_model import ATTENTION_COLOURS, CHIP_ROLE

    assert STATUS is not None
    model = _model(_row(status=STATUS, attention=Attention.RED))
    qtmodeltester.check(model, force_py=True)
    bg = Qt.ItemDataRole.BackgroundRole

    assert _data(model, "status", CHIP_ROLE) == QColor(f"#{STATUS.color}")
    assert _data(model, "status", Qt.ItemDataRole.ToolTipRole) == STATUS.description
    for column in ("issue", "title", "repo", "status", "next_action"):
        assert _data(model, column, bg) == ATTENTION_COLOURS[Attention.RED]


def test_chip_role_is_set_on_status_cells_only(qtmodeltester: Any) -> None:
    from mcp_coder.hub.ui.tree_model import CHIP_ROLE

    assert STATUS is not None
    model = _model(_row(1, status=STATUS), _row(2, status=None))
    qtmodeltester.check(model, force_py=True)
    for column in COL:
        if column != "status":
            assert _data(model, column, CHIP_ROLE) is None, column
    assert _data(model, "status", CHIP_ROLE) is not None
    assert _data(model, "status", CHIP_ROLE, row=1) is None


def test_plain_row_has_no_colours(qtmodeltester: Any) -> None:
    from PySide6.QtCore import Qt

    model = _model(_row())
    qtmodeltester.check(model, force_py=True)
    for column in COL:
        assert _data(model, column, Qt.ItemDataRole.BackgroundRole) is None
        assert _data(model, column, Qt.ItemDataRole.ForegroundRole) is None


def test_stale_part_greys_only_the_columns_reading_it(qtmodeltester: Any) -> None:
    from PySide6.QtCore import Qt

    from mcp_coder.hub.ui.tree_model import GREY

    model = _model(_row(stale=frozenset({"issue"})))
    qtmodeltester.check(model, force_py=True)
    fg = Qt.ItemDataRole.ForegroundRole
    for column in ("issue", "title", "status", "next_action"):
        assert _data(model, column, fg) == GREY
    assert _data(model, "repo", fg) is None


def test_dimmed_row_greys_every_cell(qtmodeltester: Any) -> None:
    from PySide6.QtCore import Qt

    from mcp_coder.hub.ui.tree_model import GREY

    model = _model(_row(dimmed=True))
    qtmodeltester.check(model, force_py=True)
    for column in COL:
        assert _data(model, column, Qt.ItemDataRole.ForegroundRole) == GREY


def test_next_action_tooltip_carries_the_why_lines(qtmodeltester: Any) -> None:
    from PySide6.QtCore import Qt

    why = ("Folder: C:/work/repo", "Git: Clean", "VS Code: open")
    model = _model(_row(why=why, attention_reasons=("stale label",)))
    qtmodeltester.check(model, force_py=True)
    tip = _data(model, "next_action", Qt.ItemDataRole.ToolTipRole)
    for text in ("Folder: ", "Git: ", "VS Code: ", "stale label", "listed because"):
        assert text in tip


def test_busy_text_replaces_next_action_until_cleared(qtmodeltester: Any) -> None:
    from mcp_coder.hub.ui.tree_model import HubTreeModel

    model = HubTreeModel(ORDERED_COLUMNS)
    busy = _row(status=STATUS, next_action="review plan", busy="refreshing…")
    model.apply_snapshot(make_snapshot(rows=[busy]))
    qtmodeltester.check(model, force_py=True)
    assert model.data(model.index(0, COL["next_action"])) == "refreshing…"
    assert "refreshing" not in model.data(model.index(0, COL["status"]))

    changed: list[Any] = []
    # pylint: disable-next=no-member  # inherited Qt signal
    model.dataChanged.connect(lambda tl, br, *_: changed.append((tl.row(), br)))
    model.apply_snapshot(
        make_snapshot(rows=[_row(status=STATUS, next_action="review plan")])
    )
    assert model.data(model.index(0, COL["next_action"])) == "review plan"
    assert changed and changed[0][0] == 0


def test_label_only_group_tooltip_is_its_summary(qtmodeltester: Any) -> None:
    from PySide6.QtCore import Qt

    from mcp_coder.hub.ui.tree_model import HubTreeModel

    child = _row(2)
    header = GroupNode(
        key=(DEFAULT_REPO, 100),
        label="Epic",
        row=None,
        children=[child],
        summary="(3/10)",
    )
    snapshot: HubSnapshot = make_snapshot(rows=[child], groups=(header,))
    model = HubTreeModel(ORDERED_COLUMNS)
    model.apply_snapshot(snapshot)
    qtmodeltester.check(model, force_py=True)

    tip = Qt.ItemDataRole.ToolTipRole
    assert _data(model, "title", tip) == "(3/10)"
    assert _data(model, "status", tip) is None
    assert _data(model, "title", Qt.ItemDataRole.ForegroundRole) is None


def _attention_node(lines: tuple[str, ...]) -> GroupNode:
    return GroupNode(
        key=(DEFAULT_REPO, 100),
        label="Epic",
        row=None,
        children=[_row(2), _row(3)],
        summary=None,
        attention=Attention.DARK_RED,
        attention_lines=lines,
    )


def test_label_only_group_shows_its_attention(qtmodeltester: Any) -> None:
    from PySide6.QtCore import Qt

    from mcp_coder.hub.core.groups import header_text
    from mcp_coder.hub.ui.tree_model import ATTENTION_COLOURS, HubTreeModel

    node = _attention_node(("repo#2 Issue 2",))
    model = HubTreeModel(ORDERED_COLUMNS)
    model.apply_snapshot(make_snapshot(rows=node.children, groups=(node,)))
    qtmodeltester.check(model, force_py=True)

    assert _data(model, "title", Qt.ItemDataRole.DisplayRole) == header_text(node)
    assert _data(model, "title", Qt.ItemDataRole.DisplayRole) == (
        "Epic — 2 · 1 need attention"
    )
    assert _data(model, "title", Qt.ItemDataRole.ToolTipRole) == "repo#2 Issue 2"
    for column in COL:
        assert (
            _data(model, column, Qt.ItemDataRole.BackgroundRole)
            == ATTENTION_COLOURS[Attention.DARK_RED]
        ), column


def test_changed_attention_lines_repaint_the_header(qtmodeltester: Any) -> None:
    import dataclasses

    from mcp_coder.hub.ui.tree_model import HubTreeModel

    node = _attention_node(("repo#2 Issue 2",))
    model = HubTreeModel(ORDERED_COLUMNS)
    model.apply_snapshot(make_snapshot(rows=node.children, groups=(node,)))
    qtmodeltester.check(model, force_py=True)

    changed: list[Any] = []
    # pylint: disable-next=no-member  # inherited Qt signal
    model.dataChanged.connect(lambda tl, br, *_: changed.append(tl))
    lines = ("repo#2 Issue 2", "repo#3 Issue 3")
    new = dataclasses.replace(node, attention_lines=lines)
    model.apply_snapshot(make_snapshot(rows=node.children, groups=(new,)))
    headers = [i for i in changed if not i.parent().isValid()]
    assert [(i.row(), i.column()) for i in headers] == [(0, 0)]


def _relations_row(number: int = 2) -> RowView:
    from mcp_coder.hub.core.assess.relations import RELATIONS, Relation

    relations = (
        Relation("↳", (DEFAULT_REPO, 1), "↳ sub-issue of #1"),
        Relation("⇢", (DEFAULT_REPO, 3), "⇢ blocked by #3"),
    )
    return _row(number, cells=CellMap({RELATIONS.name: relations}))


def _group_model(group_key: tuple[str, int], child: RowView) -> Any:
    from mcp_coder.hub.ui.tree_model import HubTreeModel

    header = _row(1)
    node = GroupNode(
        key=group_key, label="", row=header, children=[child], summary=None
    )
    model = HubTreeModel(ORDERED_COLUMNS)
    model.apply_snapshot(make_snapshot(rows=[header, child], groups=(node,)))
    return model


def test_group_child_title_shows_relation_symbols(qtmodeltester: Any) -> None:
    from PySide6.QtCore import Qt

    model = _group_model((DEFAULT_REPO, 1), _relations_row())
    qtmodeltester.check(model, force_py=True)
    child = model.index(0, COL["title"], model.index(0, 0))
    assert model.data(child) == "↳⇢ Issue 2"
    assert model.data(child, Qt.ItemDataRole.ToolTipRole) == (
        "↳ sub-issue of #1\n⇢ blocked by #3\nIssue 2"
    )
    issue = model.index(0, COL["issue"], model.index(0, 0))
    assert "↳" not in model.data(issue)


def test_favourites_child_title_is_plain(qtmodeltester: Any) -> None:
    from PySide6.QtCore import Qt

    from mcp_coder.hub.core.groups import FAVOURITES_KEY

    model = _group_model(FAVOURITES_KEY, _relations_row())
    qtmodeltester.check(model, force_py=True)
    child = model.index(0, COL["title"], model.index(0, 0))
    assert model.data(child) == "Issue 2"
    assert model.data(child, Qt.ItemDataRole.ToolTipRole) == "Issue 2"


def test_top_level_title_is_plain(qtmodeltester: Any) -> None:
    from PySide6.QtCore import Qt

    model = _model(_relations_row())
    qtmodeltester.check(model, force_py=True)
    assert _data(model, "title", Qt.ItemDataRole.DisplayRole) == "Issue 2"
    assert _data(model, "title", Qt.ItemDataRole.ToolTipRole) == "Issue 2"


def _band() -> Any:
    from PySide6.QtGui import QGuiApplication

    from mcp_coder.hub.ui.tree_model import header_band

    return header_band(QGuiApplication.palette())


def _assert_header(model: Any, parent: Any = None) -> None:
    """Assert bold + band on every cell of top-level row 0 (no own colour)."""
    from PySide6.QtCore import QModelIndex, Qt

    parent = parent if parent is not None else QModelIndex()
    for column in COL:
        index = model.index(0, COL[column], parent)
        font = model.data(index, Qt.ItemDataRole.FontRole)
        assert font is not None and font.bold(), column
        assert model.data(index, Qt.ItemDataRole.BackgroundRole) == _band(), column


def _assert_plain(model: Any, row: int = 0, parent: Any = None) -> None:
    from PySide6.QtCore import QModelIndex, Qt

    parent = parent if parent is not None else QModelIndex()
    for column in COL:
        index = model.index(row, COL[column], parent)
        assert model.data(index, Qt.ItemDataRole.FontRole) is None, column
        assert model.data(index, Qt.ItemDataRole.BackgroundRole) is None, column


def test_header_band_is_the_base_colour_darkened() -> None:
    from PySide6.QtGui import QColor, QPalette

    from mcp_coder.hub.ui.tree_model import header_band

    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Base, QColor("#ffffff"))
    assert header_band(palette) == QColor("#ffffff").darker(105)


def test_header_band_is_the_base_colour_lightened_in_dark() -> None:
    from PySide6.QtGui import QColor, QPalette

    from mcp_coder.hub.ui.tree_model import header_band

    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#353535"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#2a2a2a"))
    assert header_band(palette) == QColor("#2a2a2a").lighter(135)


@pytest.fixture
def dark_app_palette(qapp: Any) -> Any:
    """Set a dark application palette; restore the previous one at teardown."""
    from PySide6.QtGui import QColor, QGuiApplication, QPalette

    del qapp
    saved = QGuiApplication.palette()
    dark = QPalette()
    dark.setColor(QPalette.ColorRole.Window, QColor("#353535"))
    dark.setColor(QPalette.ColorRole.Base, QColor("#2a2a2a"))
    QGuiApplication.setPalette(dark)
    yield dark
    QGuiApplication.setPalette(saved)


def test_dark_palette_maps_attention_and_jenkins_backgrounds(
    dark_app_palette: Any, qtmodeltester: Any
) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor

    from mcp_coder.hub.core.columns.jenkins import SUCCESS_BG
    from mcp_coder.hub.ui.theme import DARK_BACKGROUNDS
    from mcp_coder.hub.ui.tree_model import HubTreeModel

    del dark_app_palette
    spec = _counting_spec({}, colour=SUCCESS_BG)
    columns = [spec, *ORDERED_COLUMNS]
    model = HubTreeModel(columns)
    model.apply_snapshot(
        make_snapshot(rows=[_row(columns=columns, attention=Attention.RED)])
    )
    model.reset_palette_cache()
    qtmodeltester.check(model, force_py=True)
    bg = Qt.ItemDataRole.BackgroundRole

    assert model.data(model.index(0, 0), bg) == QColor(DARK_BACKGROUNDS[SUCCESS_BG])
    assert model.data(model.index(0, 1 + COL["title"]), bg) == QColor(
        DARK_BACKGROUNDS["#f9c9c9"]
    )


def test_reset_palette_cache_rereads_the_palette(qapp: Any) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QGuiApplication, QPalette

    from mcp_coder.hub.ui.theme import DARK_BACKGROUNDS

    del qapp
    model = _model(_row(attention=Attention.RED))
    bg = Qt.ItemDataRole.BackgroundRole
    assert _data(model, "title", bg) == QColor("#f9c9c9")

    saved = QGuiApplication.palette()
    dark = QPalette()
    dark.setColor(QPalette.ColorRole.Window, QColor("#353535"))
    QGuiApplication.setPalette(dark)
    try:
        assert _data(model, "title", bg) == QColor("#f9c9c9")
        model.reset_palette_cache()
        assert _data(model, "title", bg) == QColor(DARK_BACKGROUNDS["#f9c9c9"])
    finally:
        QGuiApplication.setPalette(saved)


def test_group_header_with_children_is_bold_on_the_band(qtmodeltester: Any) -> None:
    model = _group_model((DEFAULT_REPO, 1), _row(2))
    qtmodeltester.check(model, force_py=True)
    _assert_header(model)
    _assert_plain(model, parent=model.index(0, 0))


def test_label_only_group_is_bold_on_the_band(qtmodeltester: Any) -> None:
    from mcp_coder.hub.ui.tree_model import HubTreeModel

    child = _row(2)
    node = GroupNode(
        key=(DEFAULT_REPO, 100), label="Epic", row=None, children=[child], summary=None
    )
    model = HubTreeModel(ORDERED_COLUMNS)
    model.apply_snapshot(make_snapshot(rows=[child], groups=(node,)))
    qtmodeltester.check(model, force_py=True)
    _assert_header(model)
    _assert_plain(model, parent=model.index(0, 0))


def test_favourites_group_is_bold_on_the_band(qtmodeltester: Any) -> None:
    from mcp_coder.hub.core.groups import FAVOURITES_KEY
    from mcp_coder.hub.ui.tree_model import HubTreeModel

    child = _row(2)
    node = GroupNode(
        key=FAVOURITES_KEY,
        label="Favourites",
        row=None,
        children=[child],
        summary=None,
    )
    model = HubTreeModel(ORDERED_COLUMNS)
    model.apply_snapshot(make_snapshot(rows=[child], groups=(node,)))
    qtmodeltester.check(model, force_py=True)
    _assert_header(model)


def test_standalone_row_is_neither_bold_nor_banded(qtmodeltester: Any) -> None:
    model = _model(_row())
    qtmodeltester.check(model, force_py=True)
    _assert_plain(model)


def test_header_with_attention_keeps_its_tint_and_is_bold(
    qtmodeltester: Any,
) -> None:
    from PySide6.QtCore import Qt

    from mcp_coder.hub.ui.tree_model import ATTENTION_COLOURS, HubTreeModel

    header = _row(1, attention=Attention.YELLOW)
    child = _row(2)
    node = GroupNode(
        key=(DEFAULT_REPO, 1), label="", row=header, children=[child], summary=None
    )
    model = HubTreeModel(ORDERED_COLUMNS)
    model.apply_snapshot(make_snapshot(rows=[header, child], groups=(node,)))
    qtmodeltester.check(model, force_py=True)
    for column in ("issue", "title", "status", "next_action"):
        index = model.index(0, COL[column])
        assert model.data(index, Qt.ItemDataRole.FontRole).bold()
        assert (
            model.data(index, Qt.ItemDataRole.BackgroundRole)
            == ATTENTION_COLOURS[Attention.YELLOW]
        )


def test_header_bold_keeps_the_view_font_size(qtmodeltester: Any) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFont

    model = _group_model((DEFAULT_REPO, 1), _row(2))
    qtmodeltester.check(model, force_py=True)
    view_font = QFont("Arial", 23)
    bold = model.data(model.index(0, COL["title"]), Qt.ItemDataRole.FontRole)
    resolved = bold.resolve(view_font)
    assert resolved.bold()
    assert resolved.pointSize() == 23


def test_next_action_header_tooltip_is_the_legend() -> None:
    from PySide6.QtCore import Qt

    from mcp_coder.hub.ui.tree_model import ATTENTION_LEGEND, HubTreeModel

    model = HubTreeModel(ORDERED_COLUMNS)
    tip = Qt.ItemDataRole.ToolTipRole
    horizontal = Qt.Orientation.Horizontal
    assert model.headerData(COL["next_action"], horizontal, tip) == ATTENTION_LEGEND
    assert model.headerData(COL["title"], horizontal, tip) is None


def test_legend_explains_grey_text_and_links() -> None:
    from PySide6.QtCore import Qt

    from mcp_coder.hub.ui.tree_model import HubTreeModel

    model = HubTreeModel(ORDERED_COLUMNS)
    legend = model.headerData(
        COL["next_action"], Qt.Orientation.Horizontal, Qt.ItemDataRole.ToolTipRole
    )
    lines = legend.splitlines()
    assert "Grey text = dimmed by the view mode, or data that is out of date." in lines
    assert (
        "Underlined numbers in the link colour (Issue, PR, Jenkins) open the issue,"
        " PR or build on a click." in lines
    )


def _counting_spec(calls: dict[str, int], colour: str | None = None) -> Any:
    """Return a column whose cell functions count their calls in ``calls``."""
    from mcp_coder.hub.core.columns.base import ColumnSpec

    def counted(name: str, value: Any) -> Any:
        def fn(row: RowView) -> Any:
            calls[name] = calls.get(name, 0) + 1
            return value(row) if callable(value) else value

        return fn

    return ColumnSpec(
        id="counted",
        header="Counted",
        order=999,
        width=10,
        default_visible=True,
        parts=frozenset({"issue"}),
        text=counted("text", lambda row: f"#{row.key[1]}"),
        sort_key=counted("sort_key", lambda row: -row.key[1]),
        background=counted("background", colour),
        tooltip=counted("tooltip", "tip"),
        filter_values=counted("filter_values", ("x",)),
        chip=counted("chip", "#00ff00"),
        link=counted("link", "#1"),
    )


def test_cell_roles_are_lookups_and_tooltip_runs_once(qtmodeltester: Any) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor

    from mcp_coder.hub.ui.tree_model import CHIP_ROLE, LINK_ROLE, HubTreeModel

    calls: dict[str, int] = {}
    spec = _counting_spec(calls, colour="#123456")
    columns = [spec, *ORDERED_COLUMNS]
    model = HubTreeModel(columns)
    model.apply_snapshot(make_snapshot(rows=[_row(columns=columns)]))
    qtmodeltester.check(model, force_py=True)
    calls.clear()

    index = model.index(0, 0)
    assert model.data(index) == "#1"
    assert model.data(index, Qt.ItemDataRole.BackgroundRole) == QColor("#123456")
    assert model.data(index, Qt.ItemDataRole.ForegroundRole) is None
    assert model.data(index, CHIP_ROLE) == QColor("#00ff00")
    assert model.data(index, LINK_ROLE) == "#1"
    assert not calls
    assert model.data(index, Qt.ItemDataRole.ToolTipRole) == "tip"
    assert calls == {"tooltip": 1}


def test_column_colour_beats_the_attention_tint(qtmodeltester: Any) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor

    from mcp_coder.hub.ui.tree_model import ATTENTION_COLOURS, HubTreeModel

    spec = _counting_spec({}, colour="#123456")
    columns = [spec, *ORDERED_COLUMNS]
    row = _row(columns=columns, attention=Attention.RED)
    model = HubTreeModel(columns)
    model.apply_snapshot(make_snapshot(rows=[row]))
    qtmodeltester.check(model, force_py=True)
    bg = Qt.ItemDataRole.BackgroundRole
    assert model.data(model.index(0, 0), bg) == QColor("#123456")
    assert (
        model.data(model.index(0, 1 + COL["title"]), bg)
        == (ATTENTION_COLOURS[Attention.RED])
    )


def test_header_title_carries_no_relation_prefix(qtmodeltester: Any) -> None:
    from mcp_coder.hub.core.assess.relations import RELATIONS, Relation
    from mcp_coder.hub.ui.tree_model import HubTreeModel

    relations = (Relation("↳", (DEFAULT_REPO, 9), "↳ sub-issue of #9"),)
    header = _row(1, cells=CellMap({RELATIONS.name: relations}))
    child = _row(2)
    node = GroupNode(
        key=(DEFAULT_REPO, 1), label="", row=header, children=[child], summary=None
    )
    model = HubTreeModel(ORDERED_COLUMNS)
    model.apply_snapshot(make_snapshot(rows=[header, child], groups=(node,)))
    qtmodeltester.check(model, force_py=True)
    assert model.data(model.index(0, COL["title"])) == "Issue 1"


def test_sort_reads_the_precomputed_sort_key(qtmodeltester: Any) -> None:
    from PySide6.QtCore import Qt

    from mcp_coder.hub.ui.tree_model import KEY_ROLE, HubTreeModel

    calls: dict[str, int] = {}
    spec = _counting_spec(calls)
    columns = [spec, *ORDERED_COLUMNS]
    header = _row(1, columns=columns)
    children = [_row(n, columns=columns) for n in (2, 3)]
    node = GroupNode(
        key=(DEFAULT_REPO, 1), label="", row=header, children=children, summary=None
    )
    loose = [_row(n, columns=columns) for n in (4, 5)]
    groups = (
        node,
        *(
            GroupNode(key=r.key, label=r.title, row=r, children=[], summary=None)
            for r in loose
        ),
    )
    model = HubTreeModel(columns)
    model.apply_snapshot(make_snapshot(rows=[header, *children, *loose], groups=groups))
    qtmodeltester.check(model, force_py=True)
    calls.clear()

    model.sort(0, Qt.SortOrder.AscendingOrder)
    assert calls.keys() <= {"tooltip"}  # the model tester re-reads tooltips
    top = [model.data(model.index(i, 0), KEY_ROLE)[1] for i in range(3)]
    assert top == [5, 4, 1]
    parent = model.index(2, 0)
    assert [model.data(model.index(i, 0, parent), KEY_ROLE)[1] for i in (0, 1)] == [
        3,
        2,
    ]
