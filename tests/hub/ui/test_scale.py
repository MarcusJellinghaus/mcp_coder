"""Scale: 10,000 rows through the publish pipeline and the tree model.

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
from typing import Any

import pytest

from mcp_coder.hub.core import actions, assess, footer, groups, links, rows
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.model import Fact, HubSnapshot, IssueKey
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.publish import PublishInputs, Registries, build_snapshot
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.state import StateView
from mcp_coder.hub.core.view_modes import VIEW_MODES
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.catalogue_config import CATALOGUE_CONFIG
from tests.hub.conftest import NOW, make_issue, make_registry

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

REPOS = 10
ISSUES_PER_REPO = 1_000
BOUND_SECONDS = 1.0
"""Coarse per-phase bound; the 200 ms target is a UAT check."""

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
        actions=actions.ACTIONS,
    )


def _with_next_action(snapshot: HubSnapshot, changed: set[IssueKey]) -> HubSnapshot:
    """Return ``snapshot`` with a new ``next_action`` on the rows in ``changed``."""
    new_rows = {
        row.key: dataclasses.replace(row, next_action="changed")
        for row in snapshot.rows
        if row.key in changed
    }
    new_groups = tuple(
        (
            dataclasses.replace(group, row=new_rows[group.row.key])
            if group.row is not None and group.row.key in new_rows
            else group
        )
        for group in snapshot.groups
    )
    return dataclasses.replace(
        snapshot,
        rows=tuple(new_rows.get(row.key, row) for row in snapshot.rows),
        groups=new_groups,
    )


def test_publish_10k_rows_under_bound() -> None:
    inputs, registries = _inputs(), _registries()
    bound = BOUND_SECONDS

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
    bound = BOUND_SECONDS

    start = time.perf_counter()
    snapshot, _ = build_snapshot(inputs, registries)
    elapsed = time.perf_counter() - start

    assert len(snapshot.rows) == (REPOS - 1) * ISSUES_PER_REPO
    assert len(snapshot.scope_rows) == REPOS * ISSUES_PER_REPO
    if _timing_checked():
        assert elapsed < bound, f"publish took {elapsed:.3f} s (bound {bound} s)"


def test_model_update_and_sort_10k_rows_under_bound(qtbot: Any) -> None:
    del qtbot
    from PySide6.QtCore import QModelIndex, Qt

    from mcp_coder.hub.ui.tree_model import HubTreeModel

    columns = sorted(COLUMNS, key=lambda c: c.order)
    title_col = [c.id for c in columns].index("title")
    snapshot, _ = build_snapshot(_inputs(), _registries())
    model = HubTreeModel(columns, [])
    model.apply_snapshot(snapshot)
    assert model.rowCount(QModelIndex()) == REPOS * ISSUES_PER_REPO
    bound = BOUND_SECONDS

    changed = {row.key for row in snapshot.rows[:: len(snapshot.rows) // 5][:5]}
    assert len(changed) == 5
    follow_up = _with_next_action(snapshot, changed)
    start = time.perf_counter()
    model.apply_snapshot(follow_up)
    elapsed = time.perf_counter() - start
    if _timing_checked():
        assert elapsed < bound, f"update took {elapsed:.3f} s (bound {bound} s)"
    for key in changed:
        view = model.row_view(model.index_of(key))
        assert view is not None and view.next_action == "changed"

    start = time.perf_counter()
    model.sort(title_col, Qt.SortOrder.DescendingOrder)
    elapsed = time.perf_counter() - start
    if _timing_checked():
        assert elapsed < bound, f"sort took {elapsed:.3f} s (bound {bound} s)"
    assert model.rowCount(QModelIndex()) == REPOS * ISSUES_PER_REPO
