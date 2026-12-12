"""Work groups in the tree: a real Next-tasks-in-groups snapshot, inline actions."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import pytest

from mcp_coder.hub.core import actions as core_actions
from mcp_coder.hub.core import assess, groups, links, rows
from mcp_coder.hub.core.actions.base import Action, ActionContext
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.model import (
    Fact,
    GroupNode,
    HubSnapshot,
    IssueKey,
    RepoName,
    RowView,
)
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.publish import PublishInputs, Registries, build_snapshot
from mcp_coder.hub.core.results import ActionResult
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.issue_cache import ME, SOURCE_NAME
from mcp_coder.hub.core.state import StateView
from mcp_coder.hub.core.view_modes import VIEW_MODES
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.builders import (
    DEFAULT_REPO,
    NOW,
    make_issue,
    make_registry,
    make_row,
    make_snapshot,
)
from tests.hub.conftest import FakeActionRunner, FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

R = DEFAULT_REPO
EPIC, ACTIVE, SLEEPING = (R, 1), (R, 2), (R, 3)
ORDERED_COLUMNS = sorted(COLUMNS, key=lambda c: c.order)


def _epic_issues() -> dict[IssueKey, IssueData]:
    """Return an epic without status or assignee, an active and a sleeping child."""
    epic: dict[str, Any] = dict(make_issue(EPIC[1]))
    epic["sub_issues"] = [
        {"repo_full_name": R, "number": n, "state": "open"}
        for n in (ACTIVE[1], SLEEPING[1])
    ]
    epic["sub_issues_total"] = 2
    active: dict[str, Any] = dict(
        make_issue(ACTIVE[1], labels=["status-04:plan-review"], assignees=["me"])
    )
    sleeping: dict[str, Any] = dict(
        make_issue(SLEEPING[1], labels=["status-01:created"])
    )
    for child in (active, sleeping):
        child["parent"] = {"repo": R, "number": EPIC[1]}
    return {
        EPIC: cast(IssueData, epic),
        ACTIVE: cast(IssueData, active),
        SLEEPING: cast(IssueData, sleeping),
    }


def _next_in_groups_snapshot() -> HubSnapshot:
    state = StateView(
        issues={key: Fact(issue, NOW) for key, issue in _epic_issues().items()},
        row_facts={},
        global_facts={SOURCE_NAME: {ME: Fact("me", NOW)}},
        memory={},
        sources={},
        cycles={},
        repo_fetched={},
        repo_errors={},
    )
    inputs = PublishInputs(
        state=state,
        registry=make_registry("repo"),
        config_error=None,
        settings=Settings({"view_mode": "next_in_groups"}),
        options=HubOptions(),
        now=NOW,
    )
    registries = Registries(
        selectors=rows.ROW_SELECTORS,
        contributors=assess.CONTRIBUTORS,
        view_modes=VIEW_MODES,
        link_builders=links.LINK_INDEX_BUILDERS,
        grouper=groups.GROUPER,
        segments=[],
    )
    snapshot, _ = build_snapshot(inputs, registries)
    return snapshot


def test_next_in_groups_tree_dims_all_but_the_next_task(qtmodeltester: Any) -> None:
    from PySide6.QtCore import QModelIndex, Qt

    from mcp_coder.hub.ui.tree_model import GREY, HubTreeModel

    model = HubTreeModel(ORDERED_COLUMNS)
    model.apply_snapshot(_next_in_groups_snapshot())
    qtmodeltester.check(model, force_py=True)

    assert model.rowCount(QModelIndex()) == 1
    top = model.index(0, 0, QModelIndex())
    assert model.rowCount(top) == 2
    children = [model.index(r, 0, top) for r in range(2)]
    assert all(model.rowCount(child) == 0 for child in children)

    def view(key: IssueKey) -> RowView:
        row = model.row_view(model.index_of(key))
        assert row is not None
        return row

    def foreground(key: IssueKey) -> Any:
        return model.data(model.index_of(key), Qt.ItemDataRole.ForegroundRole)

    assert model.row_view(top) == view(EPIC)
    assert {model.row_view(child).key for child in children} == {ACTIVE, SLEEPING}
    assert not view(SLEEPING).dimmed
    assert foreground(SLEEPING) is None
    assert view(EPIC).dimmed and view(ACTIVE).dimmed
    assert foreground(EPIC) == GREY
    assert foreground(ACTIVE) == GREY


# ---------------------------------------------------------------- inline


def _noop(ctx: ActionContext, row: RowView | None) -> ActionResult:
    del ctx, row
    return ActionResult(ok=True)


def _always(row: RowView | None, repo: RepoName | None, snap: HubSnapshot) -> bool:
    del row, repo, snap
    return True


def _row(number: int) -> RowView:
    return make_row(
        key=(R, number),
        title=f"Issue {number}",
        url=f"https://github.com/{R}/issues/{number}",
        inline_action="go",
    )


def _grouped_window(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> Any:
    """Return a window over group ``(R, 1)``: header row ``(R, 5)``, child ``(R, 1)``."""
    from PySide6.QtCore import QModelIndex

    go = Action("go", "Go", 10, "row", applies=_always, run=_noop, inline=True)
    monkeypatch.setattr(core_actions, "ACTIONS", [go])
    header, child = _row(5), _row(1)
    node = GroupNode(
        key=(R, 1), label=header.title, row=header, children=[child], summary="(0/1)"
    )
    snapshot = make_snapshot(rows=[header, child], groups=(node,))
    engine = FakeEngine(
        [snapshot], FakeActionRunner(), settings_path=tmp_path / "hub.json"
    )
    window = make_hub_window(engine)
    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.rowCount(QModelIndex()) == 1, timeout=2000)
    return window


def test_inline_click_on_grouped_child_and_header_sends_their_keys(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    window = _grouped_window(qtbot, make_hub_window, monkeypatch, tmp_path)

    window._delegate.inline_clicked.emit("go", (R, 1))
    assert window.engine.runner.calls == [("go", (R, 1), None)]

    window._delegate.inline_clicked.emit("go", (R, 5))
    assert window.engine.runner.calls[-1] == ("go", (R, 5), None)
