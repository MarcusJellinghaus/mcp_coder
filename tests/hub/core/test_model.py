"""Tests for hub.core.model: typed parts, cells, link index, empty snapshot."""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime
from typing import cast

from mcp_coder.hub.core.model import (
    CellKey,
    CellMap,
    Fact,
    LinkIndex,
    PartKey,
    RepoName,
    RepoRef,
    RowFacts,
    ViewMode,
    empty_snapshot,
)
from mcp_coder.mcp_workspace_github import IssueData

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
REPO = RepoRef(
    name=RepoName("mcp_coder"),
    full_name="owner/mcp_coder",
    repo_url="https://github.com/owner/mcp_coder",
    executor_job_path=None,
    order=0,
    auto_merge=False,
    update_issue_labels=True,
    post_issue_comments=True,
)
COUNT: PartKey[int] = PartKey("count")
MISSING: PartKey[str] = PartKey("missing")


def _issue_fact() -> Fact[IssueData]:
    return Fact(cast(IssueData, {"number": 5, "title": "t"}), NOW)


def test_row_facts_get_returns_fact_or_none() -> None:
    count_fact = Fact(3, NOW)
    facts = RowFacts(
        key=("owner/mcp_coder", 5),
        repo=REPO,
        issue=_issue_fact(),
        _parts={"count": count_fact},
    )
    assert facts.get(COUNT) is count_fact
    assert facts.get(MISSING) is None


def test_row_facts_parts_are_not_a_public_repr_field() -> None:
    facts = RowFacts(key=("owner/mcp_coder", 5), repo=REPO, issue=_issue_fact())
    assert "_parts" not in repr(facts)
    assert facts.get(COUNT) is None


def test_fact_error_defaults_to_none() -> None:
    assert Fact(None, None).error is None


def test_cell_map_get() -> None:
    pinned: CellKey[bool] = CellKey("pinned")
    other: CellKey[str] = CellKey("other")
    cells = CellMap({"pinned": True})
    assert cells.get(pinned) is True
    assert cells.get(other) is None


def test_link_index_defaults_empty() -> None:
    links = LinkIndex()
    for item in dataclasses.fields(LinkIndex):
        assert not getattr(links, item.name), item.name
    assert len(dataclasses.fields(LinkIndex)) == 10


def test_empty_snapshot_has_no_rows() -> None:
    mode = ViewMode(
        id="active", label="Active", order=0, scope="active", highlight="colours"
    )
    snapshot = empty_snapshot(mode, NOW)
    assert snapshot.rows == ()
    assert snapshot.scope_rows == ()
    assert snapshot.groups == ()
    assert not snapshot.issues
    assert snapshot.view_mode is mode
    assert snapshot.taken_at == NOW
    assert snapshot.paused_until is None
    assert snapshot.config_error is None
    assert snapshot.links == LinkIndex()
