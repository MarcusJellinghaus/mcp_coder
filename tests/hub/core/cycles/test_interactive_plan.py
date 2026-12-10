"""Tests for hub.core.cycles.interactive_plan: per-issue operations and back-off."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta

import pytest

from mcp_coder.hub.core.cycles.interactive_plan import (
    BACKOFF_BASE,
    BACKOFF_MAX,
    Backoff,
    Op,
    find_session,
    has_session,
    next_backoff,
    plan_ops,
    timer_op_failed,
)
from mcp_coder.hub.core.model import IssueKey
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.vscodeclaude.cleanup import DELETE_FAILED_REASON
from mcp_coder.workflows.vscodeclaude.types import (
    LaunchOutcome,
    SessionAction,
    StatusRow,
    VSCodeClaudeSession,
)
from tests.hub.conftest import NOW, make_issue, make_registry
from tests.hub.session_fixtures import make_session

A = "owner/a"
B = "owner/b"
UNCOVERED = "owner/other"
KNOWN = {A.casefold(): A, B.casefold(): B, UNCOVERED.casefold(): UNCOVERED}
ORDER = {A.casefold(): 0, B.casefold(): 1}


def _canonical(repo: str, number: int) -> IssueKey | None:
    name = KNOWN.get(repo.casefold())
    return None if name is None else (name, number)


def _row(repo: str, number: int, kind: object, folder: str | None = None) -> StatusRow:
    return StatusRow(repo, number, folder, kind, "", "-", "-", "")  # type: ignore[arg-type]


def _issues(
    *keys: IssueKey, stage: str = "status-01:created"
) -> dict[IssueKey, IssueData]:
    return {key: make_issue(key[1], repo=key[0], labels=[stage]) for key in keys}


def _plan(
    rows: Sequence[StatusRow],
    issues: dict[IssueKey, IssueData] | None = None,
    backoff: dict[IssueKey, Backoff] | None = None,
) -> list[Op]:
    return plan_ops(
        rows,
        issues if issues is not None else {},
        ORDER,
        _canonical,
        backoff or {},
        NOW,
    )


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        (SessionAction.DELETE, "cleanup"),
        (SessionAction.REMOVE_MISSING, "cleanup"),
        (SessionAction.RESTART, "restart"),
        (SessionAction.KEEP_ACTIVE, None),
        (SessionAction.SKIP, None),
        (SessionAction.HOLD, None),
        (SessionAction.INVESTIGATE_ZOMBIE, None),
    ],
)
def test_session_row_kinds(kind: SessionAction, expected: str | None) -> None:
    ops = _plan([_row(A, 1, kind, "C:/w/a_1")], _issues((A, 1)))

    if expected is None:
        assert not ops
    else:
        assert ops == [Op(expected, (A, 1), "C:/w/a_1")]  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("kind", "launches"),
    [
        ("create", True),
        ("create_untrusted", True),
        ("needs_branch", False),
        ("awaiting_merge", False),
    ],
)
def test_no_session_row_kinds(kind: str, launches: bool) -> None:
    ops = _plan([_row(A, 1, kind)], _issues((A, 1)))

    assert ops == ([Op("launch", (A, 1), None)] if launches else [])


def test_launch_needs_the_issue() -> None:
    assert not _plan([_row(A, 1, "create")], {})


def test_uncovered_repo_skipped() -> None:
    rows = [
        _row(UNCOVERED, 1, "create"),
        _row(UNCOVERED, 2, SessionAction.DELETE, "C:/w/o_2"),
    ]

    assert not _plan(rows, _issues((UNCOVERED, 1)))


def test_unknown_canonical_key_skipped() -> None:
    rows = [_row("ghost/repo", 1, SessionAction.DELETE, "C:/w/g_1")]

    assert not plan_ops(rows, {}, {"ghost/repo": 0}, _canonical, {}, NOW)


def test_repo_matched_case_insensitively() -> None:
    ops = _plan([_row("OWNER/A", 1, "create")], _issues((A, 1)))

    assert ops == [Op("launch", (A, 1), None)]


def test_active_backoff_skips_row() -> None:
    backoff = {(A, 1): Backoff(1, NOW + timedelta(seconds=1))}

    assert not _plan([_row(A, 1, "create")], _issues((A, 1)), backoff)


@pytest.mark.parametrize("offset", [timedelta(0), -timedelta(seconds=1)])
def test_expired_backoff_included(offset: timedelta) -> None:
    backoff = {(A, 1): Backoff(2, NOW + offset)}

    ops = _plan([_row(A, 1, "create")], _issues((A, 1)), backoff)

    assert ops == [Op("launch", (A, 1), None)]


def test_duplicate_sessions_block_launch() -> None:
    rows = [
        _row(A, 1, SessionAction.SKIP, "C:/w/a_1"),
        _row(A, 1, SessionAction.SKIP, "C:/w/a_1_b"),
        _row(A, 1, "create"),
    ]

    assert not _plan(rows, _issues((A, 1)))


def test_order_cleanups_restarts_launches() -> None:
    rows = [
        _row(A, 1, "create"),
        _row(A, 2, SessionAction.RESTART, "C:/w/a_2"),
        _row(A, 3, SessionAction.DELETE, "C:/w/a_3"),
        _row(A, 4, SessionAction.RESTART, "C:/w/a_4"),
        _row(A, 5, SessionAction.REMOVE_MISSING, "C:/w/a_5"),
    ]

    ops = _plan(rows, _issues((A, 1)))

    assert ops == [
        Op("cleanup", (A, 3), "C:/w/a_3"),
        Op("cleanup", (A, 5), "C:/w/a_5"),
        Op("restart", (A, 2), "C:/w/a_2"),
        Op("restart", (A, 4), "C:/w/a_4"),
        Op("launch", (A, 1), None),
    ]


def test_launches_by_repo_order_then_later_stage_first() -> None:
    issues = {
        **_issues((B, 1), stage="status-07:code-review"),
        **_issues((A, 1), stage="status-01:created"),
        **_issues((A, 2), stage="status-04:plan-review"),
        (A, 3): make_issue(3, repo=A),  # no status label: stage 0
        **_issues((A, 4), stage="status-04:plan-review"),
    }
    rows = [
        _row(B, 1, "create"),
        _row(A, 3, "create"),
        _row(A, 1, "create"),
        _row(A, 2, "create_untrusted"),
        _row(A, 4, "create"),
    ]

    ops = _plan(rows, issues)

    assert [op.key for op in ops] == [(A, 2), (A, 4), (A, 1), (A, 3), (B, 1)]


def test_next_backoff_doubles_and_caps() -> None:
    first = next_backoff(None, NOW)
    assert first == Backoff(1, NOW + BACKOFF_BASE)

    prev: Backoff | None = None
    delays = []
    for _ in range(8):
        prev = next_backoff(prev, NOW)
        delays.append(prev.retry_at - NOW)

    minutes = [timedelta(minutes=m) for m in (1, 2, 4, 8, 16, 30, 30, 30)]
    assert delays == minutes
    assert prev is not None and prev.failures == 8
    assert timedelta(minutes=30) == BACKOFF_MAX


def test_next_backoff_many_failures_stays_capped() -> None:
    result = next_backoff(Backoff(1000, NOW), NOW)

    assert result == Backoff(1001, NOW + BACKOFF_MAX)


def test_find_session_matches_given_or_normalised_path() -> None:
    session = make_session(1, repo=A, folder="C:/w/a_1")

    assert find_session([session], "C:/w/a_1") is session
    assert find_session([session], "C:/w/a_1/") is session
    assert find_session([session], "C:/w/a_2") is None
    assert find_session([session], None) is None


def test_has_session_compares_repo_casefolded() -> None:
    store = [make_session(1, repo="Owner/A")]

    assert has_session(store, (A, 1))
    assert not has_session(store, (A, 2))
    assert not has_session(store, (B, 1))


def _outcome(repo: str, issue: int | None, kind: str, reason: str) -> LaunchOutcome:
    return LaunchOutcome(repo, issue, kind, reason, NOW)  # type: ignore[arg-type]


def _failed(
    op: Op,
    outcomes: Sequence[LaunchOutcome] = (),
    restart_skips: dict[str, str] | None = None,
    store: Sequence[VSCodeClaudeSession] = (),
    at_capacity: frozenset[str] = frozenset(),
) -> bool:
    return timer_op_failed(
        op,
        outcomes,
        restart_skips or {},
        store,
        at_capacity,
        make_registry("a", "b"),
    )


def test_timer_restart_failed_when_its_folder_was_skipped() -> None:
    op = Op("restart", (A, 1), "C:/w/a_1")

    assert _failed(op, restart_skips={"C:/w/a_1/": "launch failed"})
    assert not _failed(op, restart_skips={"C:/w/a_2": "launch failed"})
    assert not _failed(Op("restart", (A, 1), None), restart_skips={"": "x"})


def test_timer_cleanup_failed_only_on_its_delete_failure() -> None:
    op = Op("cleanup", (A, 1), "C:/w/a_1")
    failed = _outcome(A, 1, "skipped", DELETE_FAILED_REASON)

    assert _failed(op, [failed])
    assert not _failed(op, [_outcome(A, 2, "skipped", DELETE_FAILED_REASON)])
    assert not _failed(op, [_outcome(A, 1, "skipped", "held")])
    assert not _failed(op, [_outcome(A, None, "skipped", DELETE_FAILED_REASON)])


def test_timer_launch_failed_without_session_and_with_free_slot() -> None:
    op = Op("launch", (A, 1), None)

    assert _failed(op)
    assert not _failed(op, at_capacity=frozenset({A.casefold()}))
    assert not _failed(op, store=[make_session(1, repo=A)])
