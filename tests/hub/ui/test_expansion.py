"""Tree expansion: every parent expanded by default, collapses remembered in hub.json."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.groups import (
    FAVOURITES_KEY,
    PR_GROUP_KEY,
    PR_GROUP_LABEL,
    iter_rows,
    leaf,
)
from mcp_coder.hub.core.model import (
    GroupKey,
    GroupNode,
    HubSnapshot,
    IssueKey,
    LinkIndex,
    RepoState,
    RowView,
)
from tests.hub.builders import DEFAULT_REPO, NOW, make_issue, make_row, make_snapshot
from tests.hub.fakes import FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

R = DEFAULT_REPO
LABEL_BUG_KEY: GroupKey = ("label:bug", 0)
TRUSTED = {"repo": RepoState(last_fetched=NOW)}


def _row(number: int) -> RowView:
    return make_row(
        key=(R, number),
        title=f"Issue {number}",
        url=f"https://github.com/{R}/issues/{number}",
    )


def _plain(*rows: RowView) -> HubSnapshot:
    return make_snapshot(rows=rows)


def _with_favourites(favourite: RowView, *rows: RowView) -> HubSnapshot:
    groups = (
        GroupNode(FAVOURITES_KEY, "Favourites", None, [leaf(favourite)], None),
        *(leaf(r) for r in rows),
    )
    return make_snapshot(rows=(favourite, *rows), groups=groups)


def _with_label_group(labelled: RowView, *rows: RowView) -> HubSnapshot:
    groups = (
        GroupNode(LABEL_BUG_KEY, "Label: bug", None, [leaf(labelled)], None),
        *(leaf(r) for r in rows),
    )
    return make_snapshot(rows=(labelled, *rows), groups=groups)


def _parent(
    row: RowView, *children: GroupNode, key: GroupKey | None = None
) -> GroupNode:
    """Return a node headed by ``row`` with ``children``; ``key`` defaults to the row's."""
    return GroupNode(
        key=key if key is not None else row.key,
        label=f"#{row.key[1]} {row.title}",
        row=row,
        children=list(children),
        summary=None,
    )


def _label(key: GroupKey, *children: GroupNode) -> GroupNode:
    """Return a label-only node with ``children``."""
    return GroupNode(key, f"Label {key[1]}", None, list(children), None)


def _tree(
    *groups: GroupNode,
    headers: dict[GroupKey, IssueKey | None] | None = None,
    **overrides: Any,
) -> HubSnapshot:
    """Return a snapshot of ``groups`` listing every row they hold."""
    rows = [g.row for g in groups if g.row is not None]
    rows += [row for g in groups for row in iter_rows(g)]
    return make_snapshot(
        rows=rows,
        groups=tuple(groups),
        links=LinkIndex(headers=headers or {}),
        **overrides,
    )


def _nested_groups() -> tuple[GroupNode, ...]:
    """Epic 1 > (sub-epic 2 > 3, label-only node 50 > 4), plus the PR group."""
    epic = _parent(
        _row(1),
        _parent(_row(2), leaf(_row(3))),
        _label((R, 50), leaf(_row(4))),
    )
    pr_row = make_row(key=(R, 100), title="PR 100", kind="pr")
    pr_group = GroupNode(PR_GROUP_KEY, PR_GROUP_LABEL, None, [leaf(pr_row)], None)
    return epic, pr_group


NESTED_PARENTS: set[GroupKey] = {(R, 1), (R, 2), (R, 50), PR_GROUP_KEY}


def _nested(*extra: GroupNode, **overrides: Any) -> HubSnapshot:
    return _tree(*_nested_groups(), *extra, **overrides)


def _window(
    make_hub_window: Callable[..., Any], tmp_path: Path, *snapshots: HubSnapshot
) -> tuple[Any, FakeEngine]:
    engine = FakeEngine(list(snapshots), settings_path=tmp_path / "hub.json")
    return make_hub_window(engine), engine


def _emit(qtbot: Any, window: Any, engine: FakeEngine) -> None:
    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is engine.snapshot, timeout=2000)


def _expanded(window: Any) -> dict[GroupKey, bool]:
    """Return every parent node's expansion key and whether it is expanded."""
    return {
        key: window.tree.isExpanded(index) for key, index in window.model.parent_nodes()
    }


def _collapse(window: Any, key: IssueKey) -> None:
    index = window.model.index_of(key)
    assert index.isValid()
    window.tree.collapse(index)


# ------------------------------------------------------------ pinned groups


def test_favourites_group_is_expanded_when_it_first_appears(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(
        make_hub_window,
        tmp_path,
        _plain(_row(1)),
        _with_favourites(_row(2), _row(1)),
    )
    _emit(qtbot, window, engine)
    assert not window.model.index_of(FAVOURITES_KEY).isValid()

    _emit(qtbot, window, engine)
    index = window.model.index_of(FAVOURITES_KEY)
    assert index.isValid()
    assert window.tree.isExpanded(index)


def test_favourites_group_stays_collapsed_when_it_reappears(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(
        make_hub_window,
        tmp_path,
        _with_favourites(_row(2), _row(1)),
        _plain(_row(1)),
        _with_favourites(_row(2), _row(1)),
    )
    _emit(qtbot, window, engine)
    index = window.model.index_of(FAVOURITES_KEY)
    assert window.tree.isExpanded(index)
    window.tree.collapse(index)

    _emit(qtbot, window, engine)
    assert not window.model.index_of(FAVOURITES_KEY).isValid()

    _emit(qtbot, window, engine)
    index = window.model.index_of(FAVOURITES_KEY)
    assert index.isValid()
    assert not window.tree.isExpanded(index)


def test_user_collapse_is_respected_on_later_snapshots(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(
        make_hub_window,
        tmp_path,
        _with_favourites(_row(2), _row(1)),
        _with_favourites(_row(2), _row(1), _row(3)),
    )
    _emit(qtbot, window, engine)
    index = window.model.index_of(FAVOURITES_KEY)
    assert window.tree.isExpanded(index)

    window.tree.collapse(index)
    _emit(qtbot, window, engine)
    index = window.model.index_of(FAVOURITES_KEY)
    assert index.isValid()
    assert not window.tree.isExpanded(index)


def test_label_group_is_expanded_when_it_first_appears(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(
        make_hub_window,
        tmp_path,
        _plain(_row(1)),
        _with_label_group(_row(2), _row(1)),
    )
    _emit(qtbot, window, engine)
    assert not window.model.index_of(LABEL_BUG_KEY).isValid()

    _emit(qtbot, window, engine)
    index = window.model.index_of(LABEL_BUG_KEY)
    assert index.isValid()
    assert window.tree.isExpanded(index)


def test_label_group_collapse_is_respected_on_later_snapshots(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(
        make_hub_window,
        tmp_path,
        _with_label_group(_row(2), _row(1)),
        _with_label_group(_row(2), _row(1), _row(3)),
    )
    _emit(qtbot, window, engine)
    index = window.model.index_of(LABEL_BUG_KEY)
    assert window.tree.isExpanded(index)

    window.tree.collapse(index)
    _emit(qtbot, window, engine)
    index = window.model.index_of(LABEL_BUG_KEY)
    assert index.isValid()
    assert not window.tree.isExpanded(index)


def test_label_group_stays_collapsed_when_it_reappears(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(
        make_hub_window,
        tmp_path,
        _with_label_group(_row(2), _row(1)),
        _plain(_row(1)),
        _with_label_group(_row(2), _row(1)),
    )
    _emit(qtbot, window, engine)
    index = window.model.index_of(LABEL_BUG_KEY)
    assert window.tree.isExpanded(index)
    window.tree.collapse(index)

    _emit(qtbot, window, engine)
    assert not window.model.index_of(LABEL_BUG_KEY).isValid()

    _emit(qtbot, window, engine)
    index = window.model.index_of(LABEL_BUG_KEY)
    assert index.isValid()
    assert not window.tree.isExpanded(index)


def test_favourites_extension_is_gone() -> None:
    from mcp_coder.hub.ui import extensions

    assert "favourites" not in [e.id for e in extensions.UI_EXTENSIONS]


# ------------------------------------------------------------ every parent


def test_every_parent_is_expanded_on_a_fresh_start(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(make_hub_window, tmp_path, _nested())
    _emit(qtbot, window, engine)

    assert _expanded(window) == dict.fromkeys(NESTED_PARENTS, True)
    assert window.expansion.collapsed == set()


def test_collapse_survives_a_restart(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(make_hub_window, tmp_path, _nested())
    _emit(qtbot, window, engine)
    _collapse(window, (R, 2))
    window.save_table()

    saved = json.loads((tmp_path / "hub.json").read_text(encoding="utf-8"))
    assert saved["collapsed"] == [[R, 2]]

    again, engine2 = _window(make_hub_window, tmp_path, _nested())
    _emit(qtbot, again, engine2)

    expected = {key: key != (R, 2) for key in NESTED_PARENTS}
    assert _expanded(again) == expected


def test_collapse_survives_a_refresh_and_a_sort(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(
        make_hub_window, tmp_path, _nested(), _nested(leaf(_row(5)))
    )
    _emit(qtbot, window, engine)
    _collapse(window, (R, 2))
    expected = {key: key != (R, 2) for key in NESTED_PARENTS}

    # a new top-level row: the refresh changes the structure (layoutChanged)
    _emit(qtbot, window, engine)
    assert window.model.index_of((R, 5)).isValid()
    assert _expanded(window) == expected

    window.model.sort(0)
    assert _expanded(window) == expected


def _closed_epic(*extra: RowView) -> HubSnapshot:
    """Label-only node of closed epic 10 with closed rows 11, 12; open ``extra`` top-level rows."""
    issues = {(R, n): make_issue(n, state="closed") for n in (10, 11, 12)}
    issues |= {row.key: make_issue(row.key[1]) for row in extra}
    return _tree(
        _label((R, 10), leaf(_row(11)), leaf(_row(12))),
        *(leaf(row) for row in extra),
        repos=TRUSTED,
        issues=issues,
    )


def test_collapsed_closed_epic_group_survives_a_refresh_and_a_sort(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(
        make_hub_window, tmp_path, _closed_epic(), _closed_epic(_row(5))
    )
    _emit(qtbot, window, engine)
    _collapse(window, (R, 10))
    assert window.expansion.collapsed == {(R, 10)}

    # a new top-level row: the refresh changes the structure (layoutChanged)
    _emit(qtbot, window, engine)
    assert window.model.index_of((R, 5)).isValid()
    assert not window.tree.isExpanded(window.model.index_of((R, 10)))
    assert window.expansion.collapsed == {(R, 10)}

    window.model.sort(0)
    assert not window.tree.isExpanded(window.model.index_of((R, 10)))
    assert window.expansion.collapsed == {(R, 10)}


def test_new_epic_in_a_later_snapshot_appears_expanded(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    epic = _parent(_row(10), _parent(_row(11), leaf(_row(12))))
    window, engine = _window(make_hub_window, tmp_path, _nested(), _nested(epic))
    _emit(qtbot, window, engine)
    _collapse(window, (R, 2))

    _emit(qtbot, window, engine)

    assert window.tree.isExpanded(window.model.index_of((R, 10)))
    assert window.tree.isExpanded(window.model.index_of((R, 11)))
    assert not window.tree.isExpanded(window.model.index_of((R, 2)))


def test_collapse_and_expand_update_the_set_and_schedule_a_save(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(make_hub_window, tmp_path, _nested())
    _emit(qtbot, window, engine)
    window._save_timer.stop()  # pylint: disable=protected-access

    _collapse(window, (R, 2))
    assert window.expansion.collapsed == {(R, 2)}
    assert window._save_timer.isActive()  # pylint: disable=protected-access
    window._save_timer.stop()  # pylint: disable=protected-access

    window.tree.expand(window.model.index_of((R, 2)))
    assert window.expansion.collapsed == set()
    assert window._save_timer.isActive()  # pylint: disable=protected-access


def test_leaf_toggle_changes_nothing(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(make_hub_window, tmp_path, _nested())
    _emit(qtbot, window, engine)
    window._save_timer.stop()  # pylint: disable=protected-access

    # a leaf emits no signal from the view; call the handler as it would be
    window.expansion._on_toggle(  # pylint: disable=protected-access
        window.model.index_of((R, 3)), collapsed=True
    )

    assert window.expansion.collapsed == set()
    assert not window._save_timer.isActive()  # pylint: disable=protected-access


def test_top_level_group_keeps_its_collapse_when_its_key_changes(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    # issue 5 heads the group; the group key (smallest member) moves from 2 to 7
    first = _tree(
        _parent(_row(5), leaf(_row(2)), leaf(_row(7)), key=(R, 2)),
        headers={(R, 2): (R, 5)},
    )
    second = _tree(
        _parent(_row(5), leaf(_row(7)), key=(R, 7)),
        headers={(R, 7): (R, 5)},
    )
    window, engine = _window(make_hub_window, tmp_path, first, second)
    _emit(qtbot, window, engine)
    _collapse(window, (R, 5))
    assert window.expansion.collapsed == {(R, 5)}

    _emit(qtbot, window, engine)

    index = window.model.index_of((R, 5))
    assert index.isValid()
    assert not window.tree.isExpanded(index)
    assert window.expansion.collapsed == {(R, 5)}


def test_reset_layout_forgets_collapses_and_expands_everything(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from mcp_coder.hub.ui import persistence

    window, engine = _window(make_hub_window, tmp_path, _nested())
    _emit(qtbot, window, engine)
    _collapse(window, (R, 2))
    _collapse(window, PR_GROUP_KEY)
    window.save_table()
    assert engine.settings.get(persistence.COLLAPSED_KEY) == [
        ["", -1],
        [R, 2],
    ]

    entry = window.menu("View").actions()[-1]
    assert entry.text() == "Reset layout"
    entry.trigger()

    assert window.expansion.collapsed == set()
    assert engine.settings.get(persistence.COLLAPSED_KEY) is None
    assert _expanded(window) == dict.fromkeys(NESTED_PARENTS, True)


def test_saved_key_of_a_closed_issue_is_pruned_on_the_first_snapshot(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from mcp_coder.hub.ui import persistence

    engine = FakeEngine(
        [_nested(repos=TRUSTED)],
        settings_path=tmp_path / "hub.json",
    )
    saved = [[R, 2], [R, 7], ["", 0]]
    engine.settings.update(persistence.COLLAPSED_KEY, lambda _old: saved, notify=False)
    window = make_hub_window(engine)
    assert window.expansion.collapsed == {(R, 2), (R, 7), FAVOURITES_KEY}

    _emit(qtbot, window, engine)

    assert window.expansion.collapsed == {(R, 2), FAVOURITES_KEY}
    assert not window.tree.isExpanded(window.model.index_of((R, 2)))
    assert window._save_timer.isActive()  # pylint: disable=protected-access


# ------------------------------------------------------------ prune_collapsed


def _prune(keys: set[GroupKey], **overrides: Any) -> set[GroupKey]:
    from mcp_coder.hub.ui.expansion import prune_collapsed

    values: dict[str, Any] = {"repos": TRUSTED}
    values.update(overrides)
    return prune_collapsed(keys, make_snapshot(rows=(_row(1),), **values))


def test_prune_drops_a_closed_issue() -> None:
    issues = {(R, 1): make_issue(1, state="closed")}
    assert _prune({(R, 1)}, issues=issues) == set()


def test_prune_keeps_a_closed_issue_whose_node_is_in_the_tree() -> None:
    issues = {(R, 1): make_issue(1), (R, 10): make_issue(10, state="closed")}
    groups = (_label((R, 10), leaf(_row(11))),)
    assert _prune({(R, 10)}, issues=issues, groups=groups) == {(R, 10)}


def test_prune_drops_a_missing_issue() -> None:
    assert _prune({(R, 9)}) == set()


def test_prune_keeps_an_open_issue() -> None:
    assert _prune({(R, 1)}) == {(R, 1)}


def test_prune_keeps_keys_of_a_repo_without_scope_rows() -> None:
    assert _prune({("owner/other", 3)}) == {("owner/other", 3)}


@pytest.mark.parametrize(
    "state",
    [RepoState(), RepoState(last_fetched=NOW, error="boom")],
    ids=["not_fetched", "error"],
)
def test_prune_keeps_keys_of_an_untrusted_repo(state: RepoState) -> None:
    assert _prune({(R, 9)}, repos={"repo": state}) == {(R, 9)}


def test_prune_keeps_sentinel_keys() -> None:
    keys = {FAVOURITES_KEY, PR_GROUP_KEY, LABEL_BUG_KEY}
    assert _prune(keys) == keys
