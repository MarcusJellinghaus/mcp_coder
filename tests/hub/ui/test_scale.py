"""Scale: 10,000 rows through the publish pipeline and the tree model.

Follow-up snapshots are built as the engine builds them: every row a new
object (as ``build_snapshot`` produces), then ``reuse_previous``. Model phases
run with a ``QTreeView`` attached and shown, and their timing includes the
relayout and paint (``QApplication.processEvents``).

Two bounds, one per thread: ``BUILD_BOUND_SECONDS`` for ``build_snapshot``,
which runs on the hub-publish worker, and ``UI_BOUND_SECONDS`` for each
UI-thread phase.

The row-count checks always run. The time bounds are asserted only in serial
runs: under ``-n auto`` the parallel workers compete for the CPU and the
timings say nothing about the code. CI runs this module in its own step,
serially and without coverage (``-n 0 --no-cov``), so the bounds are asserted
there. The 200 ms responsiveness target is a UAT check.
"""

from __future__ import annotations

import dataclasses
import os
import time
from datetime import timedelta
from typing import TYPE_CHECKING, Any

import pytest

from mcp_coder.hub.core import assess, footer, groups, links, rows
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.model import Fact, GroupNode, HubSnapshot, IssueKey
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.publish import (
    PublishInputs,
    Registries,
    build_snapshot,
    reuse_previous,
)
from mcp_coder.hub.core.render import render_row
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.state import StateView
from mcp_coder.hub.core.view_modes import VIEW_MODES
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.builders import NOW, make_issue, make_registry
from tests.hub.catalogue_config import CATALOGUE_CONFIG

if TYPE_CHECKING:
    from PySide6.QtWidgets import QTreeView

    from mcp_coder.hub.ui.tree_model import HubTreeModel

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

REPOS = 10
ISSUES_PER_REPO = 1_000
BUILD_BOUND_SECONDS = 2.5
"""Bound for build_snapshot: it runs on the hub-publish worker, not the UI thread.

Measured ~1.7 s serial (1.65-1.97 s on a Windows dev machine, 1.45-2.05 s on
the Windows Jenkins agent, 1.80-1.86 s on a GitHub-hosted runner), the
column-filter variant included; runs of the same build vary by up to 0.6 s.
The bound is the CI worst case plus ~20 % headroom; it catches a pipeline stage
turning quadratic, not a few percent. Most of a build is two per-row stages of
about equal cost: ``assess_row`` (the contributors) and the render stage, where
every column spec's text, sort key, background, filter values, link and chip
run once per row and column (one ``CellRender`` per cell).
"""
UI_BOUND_SECONDS = 1.0
"""Bound for each UI-thread phase (model apply + relayout, sort)."""

REPO_NAMES = [f"repo{i}" for i in range(REPOS)]
STATUS_NAMES = [label["name"] for label in CATALOGUE_CONFIG["workflow_labels"]]


def _timing_checked() -> bool:
    """Return whether time bounds are asserted: not in local xdist workers."""
    return "PYTEST_XDIST_WORKER" not in os.environ


def _state_with_issues() -> StateView:
    """Return a state with 10 repos × 1,000 open issues, one status label each."""
    issues: dict[IssueKey, Fact[IssueData]] = {}
    for name in REPO_NAMES:
        full_name = f"owner/{name}"
        for n in range(1, ISSUES_PER_REPO + 1):
            label = STATUS_NAMES[n % len(STATUS_NAMES)]
            issue = make_issue(n, repo=full_name, labels=[label])
            issues[(full_name, n)] = Fact(issue, NOW)
    return StateView(
        issues=issues,
        row_facts={},
        global_facts={},
        memory={},
        sources={},
        cycles={},
        repo_fetched={},
        repo_errors={},
    )


def _inputs(settings: Settings | None = None) -> PublishInputs:
    return PublishInputs(
        state=_state_with_issues(),
        registry=make_registry(*REPO_NAMES),
        config_error=None,
        settings=settings if settings is not None else Settings({"view_mode": "all"}),
        options=HubOptions(),
        now=NOW,
    )


def _registries() -> Registries:
    """Return the real registries the engine publishes with."""
    return Registries(
        selectors=rows.ROW_SELECTORS,
        contributors=assess.CONTRIBUTORS,
        view_modes=VIEW_MODES,
        link_builders=links.LINK_INDEX_BUILDERS,
        grouper=groups.GROUPER,
        segments=footer.SEGMENTS,
        columns=COLUMNS,
    )


def _rebuilt(snapshot: HubSnapshot, changed: set[IssueKey]) -> HubSnapshot:
    """Return ``snapshot`` with new row objects, as ``build_snapshot`` produces.

    Every row is a new object; the rows in ``changed`` get a new
    ``next_action`` and re-rendered values, the others keep equal values.
    """
    new = {
        row.key: (
            render_row(dataclasses.replace(row, next_action="changed"), COLUMNS)
            if row.key in changed
            else dataclasses.replace(row)
        )
        for row in snapshot.scope_rows
    }

    def rebuilt(node: GroupNode) -> GroupNode:
        return dataclasses.replace(
            node,
            row=new[node.row.key] if node.row is not None else None,
            children=[rebuilt(child) for child in node.children],
        )

    groups_ = tuple(rebuilt(node) for node in snapshot.groups)
    return dataclasses.replace(
        snapshot,
        scope_rows=tuple(new[row.key] for row in snapshot.scope_rows),
        rows=tuple(new[row.key] for row in snapshot.rows),
        groups=groups_,
    )


def _view(qtbot: Any, model: HubTreeModel) -> QTreeView:
    """Return a ``QTreeView`` showing ``model``, resized and shown offscreen.

    Uniform row heights and delegates as in the hub window: without uniform
    heights a ``dataChanged`` re-measures every row.
    """
    from PySide6.QtWidgets import QApplication, QTreeView

    from mcp_coder.hub.ui.delegate import install_delegates

    view = QTreeView()
    qtbot.addWidget(view)
    view.setUniformRowHeights(True)
    view.setModel(model)
    install_delegates(view, sorted(COLUMNS, key=lambda c: c.order))
    view.resize(1200, 800)
    view.show()
    QApplication.processEvents()
    return view


def _applied(qtbot: Any) -> tuple[HubSnapshot, HubTreeModel, QTreeView]:
    """Return a full snapshot, a model it is applied to and the attached view."""
    from PySide6.QtCore import QModelIndex

    from mcp_coder.hub.ui.tree_model import HubTreeModel

    snapshot, _ = build_snapshot(_inputs(), _registries())
    model = HubTreeModel(sorted(COLUMNS, key=lambda c: c.order))
    model.apply_snapshot(snapshot)
    view = _view(qtbot, model)
    assert model.rowCount(QModelIndex()) == REPOS * ISSUES_PER_REPO
    return snapshot, model, view


def _timed_apply(model: HubTreeModel, snapshot: HubSnapshot) -> float:
    """Return the seconds to apply ``snapshot`` and process the view's events."""
    from PySide6.QtWidgets import QApplication

    start = time.perf_counter()
    model.apply_snapshot(snapshot)
    QApplication.processEvents()
    return time.perf_counter() - start


def test_publish_10k_rows_under_bound() -> None:
    inputs, registries = _inputs(), _registries()
    bound = BUILD_BOUND_SECONDS

    start = time.perf_counter()
    snapshot, _ = build_snapshot(inputs, registries)
    elapsed = time.perf_counter() - start

    assert len(snapshot.rows) == REPOS * ISSUES_PER_REPO
    assert all(row.status is not None for row in snapshot.rows)
    assert all(row.next_action for row in snapshot.rows if not row.context)
    if _timing_checked():
        assert elapsed < bound, f"publish took {elapsed:.3f} s (bound {bound} s)"


def test_publish_10k_rows_with_column_filter_under_bound() -> None:
    settings = Settings({"view_mode": "all", "column_filters": {"repo": ["repo0"]}})
    inputs, registries = _inputs(settings), _registries()
    bound = BUILD_BOUND_SECONDS

    start = time.perf_counter()
    snapshot, _ = build_snapshot(inputs, registries)
    elapsed = time.perf_counter() - start

    assert len(snapshot.rows) == (REPOS - 1) * ISSUES_PER_REPO
    assert len(snapshot.scope_rows) == REPOS * ISSUES_PER_REPO
    if _timing_checked():
        assert elapsed < bound, f"publish took {elapsed:.3f} s (bound {bound} s)"


def test_model_update_with_view_10k_rows_under_bound(qtbot: Any) -> None:
    from PySide6.QtCore import QModelIndex, Qt
    from PySide6.QtWidgets import QApplication

    snapshot, model, view = _applied(qtbot)
    assert view.isVisible()
    bound = UI_BOUND_SECONDS

    changed = {row.key for row in snapshot.rows[:: len(snapshot.rows) // 5][:5]}
    assert len(changed) == 5
    follow_up = reuse_previous(snapshot, _rebuilt(snapshot, changed))
    assert follow_up.groups is not snapshot.groups
    elapsed = _timed_apply(model, follow_up)
    if _timing_checked():
        assert elapsed < bound, f"update took {elapsed:.3f} s (bound {bound} s)"
    for key in changed:
        row = model.row_view(model.index_of(key))
        assert row is not None and row.next_action == "changed"
        assert row.render["next_action"].sort_key == "changed"

    title_col = [c.id for c in sorted(COLUMNS, key=lambda c: c.order)].index("title")
    start = time.perf_counter()
    model.sort(title_col, Qt.SortOrder.DescendingOrder)
    QApplication.processEvents()
    elapsed = time.perf_counter() - start
    if _timing_checked():
        assert elapsed < bound, f"sort took {elapsed:.3f} s (bound {bound} s)"
    assert model.rowCount(QModelIndex()) == REPOS * ISSUES_PER_REPO


def test_unchanged_snapshot_with_view_10k_rows_under_bound(qtbot: Any) -> None:
    snapshot, model, view = _applied(qtbot)
    assert view.isVisible()
    bound = UI_BOUND_SECONDS

    follow_up = reuse_previous(snapshot, _rebuilt(snapshot, set()))
    assert follow_up.groups is snapshot.groups
    elapsed = _timed_apply(model, follow_up)
    if _timing_checked():
        assert elapsed < bound, f"apply took {elapsed:.3f} s (bound {bound} s)"


def test_footer_only_snapshot_10k_rows_under_bound(qtbot: Any) -> None:
    from PySide6.QtCore import QModelIndex

    snapshot, model, view = _applied(qtbot)
    assert view.isVisible()
    bound = UI_BOUND_SECONDS

    follow_up = dataclasses.replace(
        snapshot, taken_at=snapshot.taken_at + timedelta(seconds=3)
    )
    elapsed = _timed_apply(model, follow_up)
    if _timing_checked():
        assert elapsed < bound, f"apply took {elapsed:.3f} s (bound {bound} s)"
    assert model.rowCount(QModelIndex()) == REPOS * ISSUES_PER_REPO
