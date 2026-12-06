"""Shared hub test helpers: issues, catalogue, registry, rows, snapshots, fakes.

Self-contained: imports production code only, never other test packages.
Pytest applies the fixtures to every subfolder of ``tests/hub/``; test modules
import the plain helpers from ``tests.hub.conftest``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import Future
from datetime import UTC, datetime
from typing import Any

import pytest

from mcp_coder.hub.core.labels import LabelCatalogue, catalogue_from_config
from mcp_coder.hub.core.model import (
    AssessContext,
    Attention,
    CellMap,
    Fact,
    GroupNode,
    HubSnapshot,
    IssueKey,
    LinkIndex,
    RepoName,
    RepoRef,
    RowFacts,
    RowView,
    ViewMode,
)
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.results import ActionResult
from mcp_coder.hub.core.settings import Settings
from mcp_coder.mcp_workspace_github import IssueData

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
DEFAULT_REPO = "owner/repo"

ACTIVE_MODE = ViewMode("active", "Active", 10, "active", "colours")

CATALOGUE_CONFIG: dict[str, Any] = {
    "workflow_labels": [
        {
            "internal_id": "created",
            "name": "status-01:created",
            "color": "10b981",
            "description": "Fresh issue",
            "category": "human_action",
            "default": True,
        },
        {
            "internal_id": "analysed_awaiting_blocker",
            "name": "status-01b:analysed-awaiting-blocker",
            "color": "34d399",
            "description": "Analysed while blocked",
            "category": "human_action",
        },
        {
            "internal_id": "awaiting_planning",
            "name": "status-02:awaiting-planning",
            "color": "6ee7b7",
            "description": "Ready for the planning bot",
            "category": "bot_pickup",
        },
        {
            "internal_id": "planning",
            "name": "status-03:planning",
            "color": "a7f3d0",
            "description": "Bot plans",
            "category": "bot_busy",
        },
        {
            "internal_id": "plan_review",
            "name": "status-04:plan-review",
            "color": "3b82f6",
            "description": "Plan ready for review",
            "category": "human_action",
        },
    ],
    "ignore_labels": [],
}


def make_issue(  # pylint: disable=too-many-arguments
    number: int,
    *,
    repo: str = DEFAULT_REPO,
    labels: Sequence[str] = (),
    state: str = "open",
    assignees: Sequence[str] = (),
    title: str | None = None,
    updated_at: str | None = "2026-01-01T00:00:00Z",
) -> IssueData:
    """Return a cached issue of ``repo`` (``owner/name``)."""
    return {
        "number": number,
        "title": title if title is not None else f"Issue {number}",
        "body": "",
        "state": state,
        "labels": list(labels),
        "assignees": list(assignees),
        "user": None,
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": updated_at,
        "url": f"https://github.com/{repo}/issues/{number}",
        "locked": False,
        "author_association": None,
    }


def make_catalogue() -> LabelCatalogue:
    """Return the fixture catalogue: statuses 01 (default), 01b, 02, 03, 04."""
    return catalogue_from_config(CATALOGUE_CONFIG)


def make_repo_ref(name: str, order: int = 0) -> RepoRef:
    """Return the ``RepoRef`` of section ``name``, full name ``owner/<name>``."""
    return RepoRef(
        name=RepoName(name),
        full_name=f"owner/{name}",
        repo_url=f"https://github.com/owner/{name}",
        executor_job_path=None,
        order=order,
        auto_merge=False,
        update_issue_labels=True,
        post_issue_comments=True,
    )


def make_registry(*names: str) -> RepoRegistry:
    """Return a registry with one repo per name, ``order`` = position."""
    return RepoRegistry(
        refs=tuple(make_repo_ref(name, i) for i, name in enumerate(names))
    )


def make_context(**overrides: Any) -> AssessContext:
    """Return an ``AssessContext`` with fixture defaults; keywords replace fields."""
    values: dict[str, Any] = {
        "labels": make_catalogue(),
        "repos": make_registry("repo"),
        "options": HubOptions(),
        "settings": Settings({}),
        "me": "me",
        "links": LinkIndex(),
        "status_rows": {},
        "memory": {},
        "global_facts": {},
        "now": NOW,
    }
    values.update(overrides)
    return AssessContext(**values)


def _repo_of(issue: IssueData) -> str:
    return issue["url"].removeprefix("https://github.com/").split("/issues/")[0]


def make_row_facts(
    issue: IssueData,
    *,
    repo: RepoRef | None = None,
    parts: Mapping[str, Fact[Any]] | None = None,
) -> RowFacts:
    """Return the row facts of ``issue``; the repo defaults to the issue URL's."""
    if repo is None:
        repo = make_repo_ref(_repo_of(issue).split("/")[1])
    return RowFacts(
        key=(repo.full_name, issue["number"]),
        repo=repo,
        issue=Fact(issue, NOW),
        _parts=dict(parts or {}),
    )


def make_row(**overrides: Any) -> RowView:
    """Return a plain non-context row of issue 1; keywords replace fields."""
    values: dict[str, Any] = {
        "key": (DEFAULT_REPO, 1),
        "repo_name": RepoName("repo"),
        "title": "Issue 1",
        "url": f"https://github.com/{DEFAULT_REPO}/issues/1",
        "selected_by": ("active",),
        "context": False,
        "status": None,
        "category": None,
        "assignment": "none",
        "attention": Attention.NONE,
        "attention_reasons": (),
        "held": False,
        "hold_reasons": (),
        "next_action": "",
        "why": (),
        "inline_action": None,
        "cells": CellMap(),
        "priority": (0, "", 0, 1),
        "stale": frozenset(),
        "next_to_pick": False,
        "dimmed": False,
        "busy": None,
    }
    values.update(overrides)
    return RowView(**values)


def make_snapshot(
    *,
    rows: Sequence[RowView] = (),
    issues: Mapping[IssueKey, IssueData] | None = None,
    **overrides: Any,
) -> HubSnapshot:
    """Return a snapshot listing ``rows``; issues default to one per row."""
    if issues is None:
        issues = {
            row.key: make_issue(row.key[1], repo=row.key[0], title=row.title)
            for row in rows
        }
    values: dict[str, Any] = {
        "issues": issues,
        "global_facts": {},
        "links": LinkIndex(),
        "view_mode": ACTIVE_MODE,
        "scope_rows": tuple(rows),
        "rows": tuple(rows),
        "groups": tuple(
            GroupNode(key=row.key, label=row.title, row=row, children=[], summary=None)
            for row in rows
        ),
        "footer": (),
        "repos": {},
        "sources": {},
        "cycles": {},
        "taken_at": NOW,
    }
    values.update(overrides)
    return HubSnapshot(**values)


class FakeActionRunner:
    """Records action calls and returns resolved futures of scripted results."""

    def __init__(self, results: Mapping[str, ActionResult] | None = None) -> None:
        self.results = dict(results or {})
        self.calls: list[tuple[str, IssueKey | None, RepoName | None]] = []

    def run(
        self,
        action_id: str,
        key: IssueKey | None = None,
        repo: RepoName | None = None,
    ) -> Future[ActionResult]:
        """Record the call; resolve to the scripted result (unknown id: not ok)."""
        self.calls.append((action_id, key, repo))
        future: Future[ActionResult] = Future()
        future.set_result(
            self.results.get(
                action_id, ActionResult(ok=False, message=f"unknown {action_id}")
            )
        )
        return future


class FakeEngine:
    """Front-end stand-in for ``HubEngine``: emits scripted snapshots in order."""

    def __init__(
        self,
        snapshots: Sequence[HubSnapshot] = (),
        runner: FakeActionRunner | None = None,
    ) -> None:
        self._pending = list(snapshots)
        self.runner = runner if runner is not None else FakeActionRunner()
        self.snapshot: HubSnapshot = make_snapshot()
        self.on_snapshot: Callable[[HubSnapshot], None] | None = None

    def emit_next(self) -> HubSnapshot:
        """Publish the next scripted snapshot to ``on_snapshot`` and return it."""
        self.snapshot = self._pending.pop(0)
        if self.on_snapshot is not None:
            self.on_snapshot(self.snapshot)
        return self.snapshot

    def run_action(
        self,
        action_id: str,
        key: IssueKey | None = None,
        repo: RepoName | None = None,
    ) -> Future[ActionResult]:
        """Delegate to the ``FakeActionRunner``."""
        return self.runner.run(action_id, key, repo)


@pytest.fixture(name="catalogue")
def fixture_catalogue() -> LabelCatalogue:
    """The fixture label catalogue."""
    return make_catalogue()


@pytest.fixture(name="registry")
def fixture_registry() -> RepoRegistry:
    """A registry with the one repo ``owner/repo``."""
    return make_registry("repo")


@pytest.fixture(name="snapshot_builder")
def fixture_snapshot_builder() -> Callable[..., HubSnapshot]:
    """The ``make_snapshot`` builder."""
    return make_snapshot


@pytest.fixture(name="fake_engine")
def fixture_fake_engine() -> FakeEngine:
    """A ``FakeEngine`` without scripted snapshots."""
    return FakeEngine()
