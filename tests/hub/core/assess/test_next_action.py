"""Tests for hub.core.assess.next_action: ``NextActionContributor``."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import pytest

from mcp_coder.hub.core.assess import CONTRIBUTORS
from mcp_coder.hub.core.assess.attention import AttentionContributor
from mcp_coder.hub.core.assess.awaiting_blocker import AwaitingBlockerContributor
from mcp_coder.hub.core.assess.base import RowDraft, assess_row
from mcp_coder.hub.core.assess.epic import EpicContributor
from mcp_coder.hub.core.assess.hold import HoldContributor
from mcp_coder.hub.core.assess.interactive_session import (
    InteractiveSessionContributor,
)
from mcp_coder.hub.core.assess.jenkins_cell import JenkinsCellContributor
from mcp_coder.hub.core.assess.jenkins_mismatch import JenkinsMismatchContributor
from mcp_coder.hub.core.assess.next_action import NextActionContributor
from mcp_coder.hub.core.assess.pr_cell import PrCellContributor
from mcp_coder.hub.core.assess.priority import PriorityContributor
from mcp_coder.hub.core.assess.relations import RelationsContributor
from mcp_coder.hub.core.assess.status import StatusContributor
from mcp_coder.hub.core.assess.tasks import TasksContributor
from mcp_coder.hub.core.columns.basic import NEXT_ACTION_COLUMN
from mcp_coder.hub.core.model import (
    AssessContext,
    Attention,
    Fact,
    HoldReason,
    PartKey,
    RowFacts,
    RowView,
)
from mcp_coder.hub.core.sources.sessions import (
    SESSIONS,
    SESSIONS_SUMMARY,
    SessionPart,
)
from mcp_coder.workflows.vscodeclaude.types import SessionAction, StatusRow
from tests.hub.conftest import (
    DEFAULT_REPO,
    NOW,
    FnContributor,
    make_assessment,
    make_context,
    make_issue,
    make_row_facts,
    make_session,
)

KEY = (DEFAULT_REPO, 1)
S02 = "status-02:awaiting-planning"
S03 = "status-03:planning"
S04 = "status-04:plan-review"
SUMMARY_OK: dict[PartKey[Any], Fact[Any]] = {SESSIONS_SUMMARY: Fact(1, NOW)}


def _part(folder: str = "C:/w/repo_1", *, tbd: bool = False) -> SessionPart:
    return SessionPart(make_session(1, folder=folder), make_assessment(folder), tbd)


def _sessions(
    *parts: SessionPart, error: str | None = None
) -> Fact[tuple[SessionPart, ...]]:
    return Fact(parts, NOW, error=error)


def _session_row(action: str = "(active)") -> StatusRow:
    return StatusRow(
        repo_full_name=DEFAULT_REPO,
        number=1,
        folder="C:/w/repo_1",
        kind=SessionAction.KEEP_ACTIVE,
        status="status-04:plan-review",
        git="Clean",
        vscode="Running (title)",
        action=action,
    )


def _launch_row() -> StatusRow:
    return StatusRow(
        repo_full_name=DEFAULT_REPO,
        number=1,
        folder=None,
        kind="create",
        status="status-04:plan-review",
        git="-",
        vscode="-",
        action="-> Create and start",
    )


def _facts(
    labels: Sequence[str] = (S04,),
    *,
    assignees: Sequence[str] = (),
    sessions: Fact[tuple[SessionPart, ...]] | None = None,
) -> RowFacts:
    parts = {SESSIONS.name: sessions} if sessions is not None else {}
    return make_row_facts(
        make_issue(1, labels=labels, assignees=assignees), parts=parts
    )


def _hold(reason: str) -> FnContributor:
    def fn(_facts: RowFacts, _ctx: AssessContext, draft: RowDraft) -> None:
        draft.held = True
        draft.hold_reasons.append(HoldReason(reason))

    return FnContributor("hold", 200, fn)


def _row(
    facts: RowFacts,
    ctx: AssessContext | None = None,
    *,
    extra: Sequence[FnContributor] = (),
    selected_by: tuple[str, ...] = ("active",),
) -> RowView:
    return assess_row(
        facts,
        ctx or make_context(global_facts=SUMMARY_OK),
        [*CONTRIBUTORS, *extra],
        selected_by=selected_by,
        stale=frozenset(),
    )


def test_contributor_spec() -> None:
    assert [(c.name, c.order) for c in CONTRIBUTORS] == [
        ("status", 100),
        ("pr_cell", 110),
        ("attention", 120),
        ("tasks", 130),
        ("hold", 150),
        ("relations", 160),
        ("jenkins_cell", 150),
        ("jenkins_mismatch", 200),
        ("epic", 200),
        ("priority", 250),
        ("next_action", 300),
        ("interactive_session", 310),
        ("awaiting_blocker", 320),
    ]
    assert isinstance(CONTRIBUTORS[0], StatusContributor)
    assert isinstance(CONTRIBUTORS[1], PrCellContributor)
    assert isinstance(CONTRIBUTORS[2], AttentionContributor)
    assert isinstance(CONTRIBUTORS[3], TasksContributor)
    assert isinstance(CONTRIBUTORS[4], HoldContributor)
    assert isinstance(CONTRIBUTORS[5], RelationsContributor)
    assert isinstance(CONTRIBUTORS[6], JenkinsCellContributor)
    assert isinstance(CONTRIBUTORS[7], JenkinsMismatchContributor)
    assert isinstance(CONTRIBUTORS[8], EpicContributor)
    assert isinstance(CONTRIBUTORS[9], PriorityContributor)
    assert isinstance(CONTRIBUTORS[10], NextActionContributor)
    assert isinstance(CONTRIBUTORS[11], InteractiveSessionContributor)
    assert isinstance(CONTRIBUTORS[12], AwaitingBlockerContributor)


def test_sessions_error_comes_first() -> None:
    sessions = _sessions(_part(), _part("C:/w/repo_1b"), error="locked")
    ctx = make_context(status_rows={KEY: _session_row()}, global_facts=SUMMARY_OK)
    row = _row(_facts(sessions=sessions), ctx, extra=[_hold("blocked")])
    assert row.next_action == "sessions error: locked"


def test_duplicate_sessions_are_dark_red() -> None:
    sessions = _sessions(_part(), _part("C:/w/repo_1b"))
    ctx = make_context(status_rows={KEY: _session_row()}, global_facts=SUMMARY_OK)
    row = _row(_facts(sessions=sessions), ctx)
    assert row.next_action == "duplicate sessions"
    assert row.attention is Attention.DARK_RED
    assert "2+ sessions for this issue" in row.attention_reasons


def test_to_be_deleted_sessions_do_not_count_as_duplicates() -> None:
    sessions = _sessions(_part(), _part("C:/w/repo_1b", tbd=True))
    ctx = make_context(status_rows={KEY: _session_row()}, global_facts=SUMMARY_OK)
    row = _row(_facts(sessions=sessions), ctx)
    assert row.next_action == "(active)"
    assert row.attention is Attention.NONE


@pytest.mark.parametrize(
    "summary",
    [{}, {SESSIONS_SUMMARY: Fact(1, NOW, error="locked")}],
    ids=["never succeeded", "in error"],
)
def test_launch_row_while_sessions_unknown(
    summary: dict[PartKey[Any], Fact[Any]],
) -> None:
    ctx = make_context(status_rows={KEY: _launch_row()}, global_facts=summary)
    assert _row(_facts(), ctx).next_action == "sessions unknown"


def test_launch_row_after_sessions_succeeded() -> None:
    ctx = make_context(status_rows={KEY: _launch_row()}, global_facts=SUMMARY_OK)
    row = _row(_facts(), ctx)
    assert row.next_action == "-> Create and start"
    assert row.why == ()


@pytest.mark.parametrize("action", ["(active)", "!! status-04 is not eligible"])
def test_status_row_text_unchanged(action: str) -> None:
    ctx = make_context(status_rows={KEY: _session_row(action)}, global_facts=SUMMARY_OK)
    row = _row(_facts(), ctx, extra=[_hold("blocked")])
    assert row.next_action == action


def test_held() -> None:
    assert _row(_facts(), extra=[_hold("blocked by #2")]).next_action == (
        "held: blocked by #2"
    )


@pytest.mark.parametrize(
    "labels", [("status-99:mystery",), (S02, S04)], ids=["unknown", "two"]
)
def test_check_status_labels(labels: tuple[str, ...]) -> None:
    assert _row(_facts(labels)).next_action == "check status labels"


@pytest.mark.parametrize(
    ("label", "text"), [(S02, "bot: waiting"), (S03, "bot: running")]
)
def test_bot_categories(label: str, text: str) -> None:
    assert _row(_facts((label,), assignees=["me"])).next_action == text


def test_assigned() -> None:
    row = _row(_facts(assignees=["alice", "bob"]))
    assert row.next_action == "assigned to @alice, @bob"


def test_unassigned() -> None:
    assert _row(_facts()).next_action == "unassigned"
    assert _row(_facts(())).next_action == "unassigned"


def test_context_rows_get_no_next_action() -> None:
    ctx = make_context(status_rows={KEY: _session_row()}, global_facts=SUMMARY_OK)
    row = _row(_facts(sessions=_sessions(_part())), ctx, selected_by=("all_open",))
    assert row.context is True
    assert row.next_action == ""
    assert row.why == ()


def test_why_lines() -> None:
    part = _part()
    ctx = make_context(status_rows={KEY: _session_row()}, global_facts=SUMMARY_OK)
    row = _row(_facts(sessions=_sessions(part)), ctx)
    assert list(row.why) == part.assessment.to_explain().splitlines()


def test_next_action_tooltip_has_no_session_lines() -> None:
    ctx = make_context(status_rows={KEY: _session_row()}, global_facts=SUMMARY_OK)
    row = _row(_facts(sessions=_sessions(_part())), ctx)
    tooltip = NEXT_ACTION_COLUMN.tooltip(row)
    assert tooltip is not None
    assert "Folder:" not in tooltip
    assert "VS Code:" not in tooltip
