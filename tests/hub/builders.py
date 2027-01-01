"""Plain builders for hub tests.

Issues, catalogue, registry, context, rows, snapshots and contributors, plus
a thread-poll helper for stack-sampling tests.
Self-contained: imports production code and sibling modules of ``tests/hub``
only, never other test packages.
"""

from __future__ import annotations

import sys
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from types import CodeType
from typing import Any, cast

import pytest

from mcp_coder.config.label_config import LabelCatalogue, catalogue_from_config
from mcp_coder.hub.core.assess.base import RowDraft
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.columns.base import ColumnSpec
from mcp_coder.hub.core.groups import leaf
from mcp_coder.hub.core.model import (
    AssessContext,
    Attention,
    CellKey,
    CellMap,
    ConfigProblem,
    Fact,
    HubSnapshot,
    IssueKey,
    LinkIndex,
    PartKey,
    RepoName,
    RepoRef,
    RowFacts,
    RowView,
    Scope,
    ViewMode,
)
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.render import render_row
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.rows.base import RowSelector
from mcp_coder.hub.core.settings import Settings
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.catalogue_config import CATALOGUE_CONFIG

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
DEFAULT_REPO = "owner/repo"

ACTIVE_MODE = ViewMode("active", "Active", 10, "active", "colours")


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
    """Return a cached issue of ``repo`` (``owner/name``) with no open blocker.

    ``blocked_by_open`` is ``0``: a missing count reads as unknown, which the
    hold contributor reports as a why-line on every row.
    """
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
        "blocked_by_open": 0,
    }


def make_ref(repo: str, number: int, state: str = "open") -> dict[str, Any]:
    """Return a link ref as the issue cache stores it."""
    return {"repo_full_name": repo, "number": number, "state": state}


def make_linked_issue(  # pylint: disable=too-many-arguments
    repo: str,
    number: int,
    *,
    state: str = "open",
    labels: Sequence[str] = (),
    sub_issues: list[dict[str, Any]] | None = None,
    sub_issues_total: int | None = None,
    parent: IssueKey | None = None,
    blocked_by: list[dict[str, Any]] | None = None,
    blocked_by_open: int | None | str = "unset",
) -> tuple[IssueKey, IssueData]:
    """Return ``(key, issue)`` with the given link fields.

    ``blocked_by_open`` defaults to the number of open-state ``blocked_by``
    refs; pass an int or ``None`` to set the count as given.
    """
    data: dict[str, Any] = dict(
        make_issue(number, repo=repo, state=state, labels=labels)
    )
    if sub_issues is not None:
        data["sub_issues"] = sub_issues
    if sub_issues_total is not None:
        data["sub_issues_total"] = sub_issues_total
    if parent is not None:
        data["parent"] = {"repo": parent[0], "number": parent[1]}
    if blocked_by is not None:
        data["blocked_by"] = blocked_by
    if blocked_by_open == "unset":
        if blocked_by is not None:
            data["blocked_by_open"] = sum(r["state"] == "open" for r in blocked_by)
    else:
        data["blocked_by_open"] = blocked_by_open
    return (repo, number), cast(IssueData, data)


def make_catalogue() -> LabelCatalogue:
    """Return the fixture catalogue.

    Statuses 01 (default), 01b, 02, 03, 04 and 06f (failure); 01, 04 and 06f
    are session-eligible. Ignore labels ``Epic`` (epic, ignore_status),
    ``Overview`` (epic) and ``wait``.
    """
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


def make_config_problem(
    message: str = "config.toml: invalid TOML", line: int | None = None
) -> ConfigProblem:
    """Return the ``ConfigProblem`` of a faulty ``config.toml``."""
    return ConfigProblem(Path("config.toml"), line, message)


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
    """Return a rendered non-context row of issue 1; keywords replace fields.

    ``columns`` (default ``COLUMNS``) are the columns rendered into ``render``.
    """
    columns: Sequence[ColumnSpec] = overrides.pop("columns", COLUMNS)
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
        "cells": CellMap(),
        "priority": (0, "", 0, 1),
        "stale": frozenset(),
        "next_to_pick": False,
        "dimmed": False,
        "busy": None,
    }
    values.update(overrides)
    return render_row(RowView(**values), columns)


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
        "groups": tuple(leaf(row) for row in rows),
        "footer": (),
        "repos": {},
        "sources": {},
        "cycles": {},
        "taken_at": NOW,
    }
    values.update(overrides)
    return HubSnapshot(**values)


def issue_facts(
    *numbers: int, repo: str = DEFAULT_REPO, at: datetime | None = NOW
) -> dict[IssueKey, Fact[IssueData]]:
    """Return issue facts of ``repo`` keyed ``(repo, number)``, read at ``at``."""
    return {(repo, n): Fact(make_issue(n, repo=repo), at) for n in numbers}


def select_all(
    name: str = "active", order: int = 10, scopes: Sequence[Scope] = ("active", "all")
) -> RowSelector:
    """Return a row selector picking every cached issue."""
    return RowSelector(name, order, frozenset(scopes), lambda issues, *_: set(issues))


@dataclass(frozen=True)
class FnContributor:
    """Row contributor whose rule is a plain function."""

    name: str
    order: int
    fn: Callable[[RowFacts, AssessContext, RowDraft], None]

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Apply ``fn``."""
        self.fn(facts, ctx, draft)


PART_CELL: CellKey[tuple[Any, str | None] | None] = CellKey("part")


def part_cell(part: str) -> FnContributor:
    """Return a contributor copying ``(value, error)`` of the row part into a cell."""

    def fn(facts: RowFacts, _ctx: AssessContext, draft: RowDraft) -> None:
        fact = facts.get(PartKey[Any](part))
        draft.set_cell(PART_CELL, (fact.value, fact.error) if fact else None)

    return FnContributor(f"part-{part}", 500, fn)


def wait_for_top_frame(
    thread: threading.Thread, code: CodeType, timeout: float = 2.0
) -> None:
    """Wait until ``thread``'s innermost frame runs ``code``; fail the test on timeout.

    ``thread.start()`` returns before the thread reaches its blocking call, so a
    test sampling its stack polls here first.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        # Private but documented; the only way to read another thread's stack.
        frames = sys._current_frames()  # pylint: disable=protected-access
        frame = frames.get(thread.ident) if thread.ident is not None else None
        if frame is not None and frame.f_code is code:
            return
        time.sleep(0.005)
    pytest.fail(f"{thread.name} never reached {code.co_name}")
