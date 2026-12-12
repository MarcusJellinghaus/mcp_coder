"""Chained loop of a ``status-01b`` issue: park, wait, re-analyse, approve.

Runs the pure seams in the order the coordinator, vscodeclaude and the hub
apply them, against the bundled ``labels.json``.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, cast

from mcp_coder.config.label_config import (
    get_labels_config_path,
    get_promotions,
    load_labels_config,
)
from mcp_coder.hub.core.assess import CONTRIBUTORS
from mcp_coder.hub.core.assess.base import assess_row
from mcp_coder.hub.core.labels import load_label_catalogue
from mcp_coder.hub.core.links import LINK_INDEX_BUILDERS, build_links
from mcp_coder.hub.core.model import Fact, RowView
from mcp_coder.hub.core.sources.sessions import SESSIONS_SUMMARY
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflow_utils.issue_helpers import has_open_blocker
from mcp_coder.workflows.coordinator.core import _filter_eligible_issues
from mcp_coder.workflows.coordinator.park import issues_to_park
from mcp_coder.workflows.vscodeclaude.config import get_vscodeclaude_config
from mcp_coder.workflows.vscodeclaude.issues import (
    _filter_eligible_vscodeclaude_issues,
)
from mcp_coder.workflows.vscodeclaude.status import status_rows
from mcp_coder.workflows.vscodeclaude.types import StatusRow
from tests.hub.builders import (
    DEFAULT_REPO,
    NOW,
    make_context,
    make_issue,
    make_registry,
    make_row_facts,
)

S01B = "status-01b:analysed-awaiting-blocker"
S02 = "status-02:awaiting-planning"
CREATE = "-> Create and start"


def _ref(number: int, state: str) -> dict[str, Any]:
    return {"repo_full_name": DEFAULT_REPO, "number": number, "state": state}


def _issue(
    number: int,
    labels: Sequence[str],
    *,
    open_count: int,
    refs: list[dict[str, Any]],
    assignees: Sequence[str] = ("me",),
) -> IssueData:
    data: dict[str, Any] = dict(make_issue(number, labels=labels, assignees=assignees))
    data["blocked_by_open"] = open_count
    data["blocked_by"] = refs
    return cast(IssueData, data)


def _relabel(issue: IssueData, old: str, new: str) -> IssueData:
    """Return a copy of ``issue`` with label ``old`` replaced by ``new``."""
    data: dict[str, Any] = dict(issue)
    data["labels"] = [new if label == old else label for label in issue["labels"]]
    return cast(IssueData, data)


def _approve(issue: IssueData, labels_config: dict[str, Any]) -> str:
    """Return the label a simulated ``/approve`` moves ``issue`` to.

    ``promotes_to_when_blocked`` while the issue has an open blocker and the
    label defines one, else ``promotes_to``.
    """
    for current, to, blocked in get_promotions(labels_config):
        if current in issue["labels"]:
            return blocked if has_open_blocker(issue) and blocked else to
    raise AssertionError(f"no promotion for {issue['labels']}")


def _hub_row(issue: IssueData, blocker: IssueData, rows: list[StatusRow]) -> RowView:
    """Assess the hub row of ``issue`` with ``blocker`` in the issue cache."""
    catalogue = load_label_catalogue()
    registry = make_registry("repo")
    links = build_links(
        LINK_INDEX_BUILDERS,
        {
            (DEFAULT_REPO, issue["number"]): issue,
            (DEFAULT_REPO, blocker["number"]): blocker,
        },
        catalogue,
        registry,
    )
    ctx = make_context(
        labels=catalogue,
        repos=registry,
        links=links,
        status_rows={(row.repo_full_name, row.number): row for row in rows},
        global_facts={SESSIONS_SUMMARY: Fact(1, NOW)},
    )
    return assess_row(
        make_row_facts(issue),
        ctx,
        CONTRIBUTORS,
        selected_by=("active",),
        stale=frozenset(),
    )


def test_ignore_label_alone_never_parks() -> None:
    labels_config = load_labels_config(get_labels_config_path())
    unblocked = _issue(1, (S02, "wait"), open_count=0, refs=[])
    blocked = _issue(1, (S02, "wait"), open_count=1, refs=[_ref(2, "open")])

    assert not issues_to_park([unblocked], labels_config)
    assert not issues_to_park([blocked], labels_config)


def test_park_wait_reanalyse_approve_loop() -> None:
    labels_config = load_labels_config(get_labels_config_path())
    blocker = make_issue(2)
    issue = _issue(1, (S02,), open_count=1, refs=[_ref(2, "open")])

    # Park: the coordinator moves the blocked status-02 issue to status-01b.
    candidates = issues_to_park([issue], labels_config)
    assert [c.to_label for c in candidates] == [S01B]
    issue = _relabel(issue, S02, S01B)
    blocked = issue

    # Wait: no session while the blocker is open; the hub names the blocker.
    assert not _filter_eligible_vscodeclaude_issues([issue], "me")
    held = _hub_row(issue, blocker, [])
    assert held.next_action == "on hold: blocked by #2"
    assert "re-analysis once it closes" in held.why

    # Release: the blocker closes, vscodeclaude starts a re-analysis session.
    blocker = make_issue(2, state="closed")
    issue = _issue(1, (S01B,), open_count=0, refs=[_ref(2, "closed")])
    eligible = _filter_eligible_vscodeclaude_issues([issue], "me")
    assert eligible == [issue]
    rows = status_rows(
        [],
        {},
        [(DEFAULT_REPO, i) for i in eligible],
        set(),
        set(),
        set(),
        repo_filter=None,
    )
    assert [(row.kind, row.action) for row in rows] == [("create", CREATE)]
    vscodeclaude = get_vscodeclaude_config(S01B)
    assert vscodeclaude is not None
    assert vscodeclaude["commands"][0] == "/issue_analyse_supervisor"
    row = _hub_row(issue, blocker, rows)
    assert row.next_action == "your turn: /issue_analyse_supervisor"
    assert "blocker #2 closed — re-analysis" in row.why

    # Approve: stays parked while blocked, else moves on to the coordinator.
    assert _approve(blocked, labels_config) == S01B
    assert _approve(issue, labels_config) == S02
    issue = _relabel(issue, S01B, S02)
    assert _filter_eligible_issues([issue]) == [issue]
