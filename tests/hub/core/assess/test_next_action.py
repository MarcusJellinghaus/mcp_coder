"""Tests for hub.core.assess.next_action: ``NextActionContributor``."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest

from mcp_coder.hub.core.assess.session_action import (
    GONE_OFF,
    GONE_REMOVED,
    GONE_RESTART,
)
from mcp_coder.hub.core.assess.turn import TURN_BOT_WAIT, TURN_CELL, TURN_DONE
from mcp_coder.hub.core.model import (
    Attention,
    Fact,
    PartKey,
)
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.issue_cache import LAUNCH_PREVIEW, LaunchPreview
from mcp_coder.hub.core.sources.sessions import (
    SESSIONS_SUMMARY,
)
from mcp_coder.workflows.vscodeclaude.types import (
    DirtyReason,
    SessionAction,
    SessionAssessment,
)
from tests.hub.builders import (
    DEFAULT_REPO,
    NOW,
    make_issue,
)
from tests.hub.core.assess.next_action_rows import (
    BLOCKER,
    OFF,
    ON,
    _assessment,
    _ctx,
    _facts,
    _part,
    _row,
    _sessions,
)


@dataclass(frozen=True)
class SessionCase:
    """One live session and the text and attention its row shows."""

    assessment: SessionAssessment
    text: str
    attention: Attention = Attention.NONE
    settings: Settings = OFF
    no_launch: bool = False


def _closed_issue(
    git: str = "Clean", reason: str = "", dirty_reason: DirtyReason | None = None
) -> SessionAssessment:
    """Return a closed session of a closed, no longer eligible issue."""
    return _assessment(
        git=git, reason=reason, dirty_reason=dirty_reason, is_open=False, eligible=False
    )


SESSION_CASES = [
    pytest.param(
        SessionCase(
            _assessment(
                active=True,
                git="Missing",
                action=SessionAction.INVESTIGATE_ZOMBIE,
            ),
            "close the stray VS Code window",
            Attention.RED,
        ),
        id="zombie",
    ),
    pytest.param(
        SessionCase(
            _assessment(active=True, action=SessionAction.KEEP_ACTIVE),
            "continue in VS Code",
        ),
        id="open",
    ),
    pytest.param(
        SessionCase(
            _assessment(
                active=True, git="Missing", action=SessionAction.INVESTIGATE_ZOMBIE
            ),
            "close the stray VS Code window",
            Attention.RED,
            settings=ON,
        ),
        id="zombie_on",
    ),
    pytest.param(
        SessionCase(
            _assessment(git="Dirty", reason="dirty"),
            "double-click Session to reopen",
        ),
        id="dirty_reopenable",
    ),
    pytest.param(
        SessionCase(
            _closed_issue(git="Dirty", reason="dirty"),
            "commit/push or discard changes",
            Attention.YELLOW,
        ),
        id="dirty_no_reason",
    ),
    pytest.param(
        SessionCase(
            _closed_issue(git="Dirty", reason="dirty", dirty_reason="uncommitted"),
            "commit/push or discard changes",
            Attention.YELLOW,
        ),
        id="dirty_uncommitted",
    ),
    pytest.param(
        SessionCase(
            _closed_issue(git="Dirty", reason="dirty", dirty_reason="unpushed"),
            "push or drop local commits/stash",
            Attention.YELLOW,
        ),
        id="dirty_unpushed",
    ),
    pytest.param(
        SessionCase(
            _closed_issue(git="Dirty", reason="dirty", dirty_reason="stash"),
            "push or drop local commits/stash",
            Attention.YELLOW,
        ),
        id="dirty_stash",
    ),
    pytest.param(
        SessionCase(
            _closed_issue(),
            "folder removed after 5 min closed",
            settings=ON,
        ),
        id="would_delete_on",
    ),
    pytest.param(
        SessionCase(_closed_issue(), "remove folder (right-click)"),
        id="would_delete_off",
    ),
    pytest.param(
        SessionCase(
            _assessment(stale=True, eligible=False),
            "folder removed after 5 min closed",
            settings=ON,
        ),
        id="stale_on",
    ),
    pytest.param(
        SessionCase(
            _assessment(stale=True, eligible=False),
            "double-click Session to reopen",
        ),
        id="stale_off",
    ),
    pytest.param(
        SessionCase(_assessment(), "reopens automatically", settings=ON),
        id="reopenable_on",
    ),
    pytest.param(
        SessionCase(_assessment(), "double-click Session to reopen"),
        id="reopenable_off",
    ),
    pytest.param(
        SessionCase(
            _assessment(), "double-click Session to reopen", settings=ON, no_launch=True
        ),
        id="reopenable_no_launch",
    ),
    pytest.param(
        SessionCase(
            _closed_issue(
                git="Error", reason="unverified git status (Error), non-empty"
            ),
            "session skipped: unverified git status (Error), non-empty",
            Attention.YELLOW,
        ),
        id="skip",
    ),
    pytest.param(
        SessionCase(
            _assessment(no_status_label=True, reason="no status label"),
            "session skipped: no status label",
            Attention.YELLOW,
            settings=ON,
        ),
        id="no_status_label_on",
    ),
    pytest.param(
        SessionCase(
            _assessment(git="Dirty", no_status_label=True, reason="dirty"),
            "session skipped: dirty",
            Attention.YELLOW,
            settings=ON,
        ),
        id="dirty_no_status_label_on",
    ),
]


@pytest.mark.parametrize("case", SESSION_CASES)
def test_session_rows(case: SessionCase) -> None:
    ctx = _ctx(settings=case.settings, no_launch=case.no_launch)
    row = _row(_facts(sessions=_sessions(_part(case.assessment))), ctx)
    assert row.next_action == case.text
    assert row.attention is case.attention


def _gone(**kwargs: Any) -> SessionAssessment:
    """Return a closed session whose folder no longer exists."""
    return _assessment(git="Missing", action=SessionAction.REMOVE_MISSING, **kwargs)


LISTS_KEY: dict[PartKey[Any], Fact[Any]] = {
    SESSIONS_SUMMARY: Fact(1, NOW),
    LAUNCH_PREVIEW: Fact(LaunchPreview(eligible=((DEFAULT_REPO, make_issue(1)),)), NOW),
}
"""Global facts whose launch preview lists ``KEY`` as eligible."""


@pytest.mark.parametrize(
    ("assessment", "settings", "global_facts", "text", "turn"),
    [
        (_gone(), OFF, None, GONE_OFF, TURN_DONE),
        (_gone(), ON, LISTS_KEY, GONE_RESTART, TURN_BOT_WAIT),
        (_gone(dependency_blocked=True), ON, LISTS_KEY, GONE_REMOVED, TURN_DONE),
        (
            _gone(is_open=False, eligible=False),
            ON,
            LISTS_KEY,
            GONE_REMOVED,
            TURN_DONE,
        ),
        (_gone(unknown=True), ON, LISTS_KEY, GONE_REMOVED, TURN_DONE),
    ],
    ids=["off", "on eligible", "on blocked", "on closed issue", "on unknown"],
)
def test_folder_gone(
    assessment: SessionAssessment,
    settings: Settings,
    global_facts: dict[PartKey[Any], Fact[Any]] | None,
    text: str,
    turn: str,
) -> None:
    row = _row(
        _facts(sessions=_sessions(_part(assessment))),
        _ctx(settings=settings, global_facts=global_facts),
    )
    assert row.next_action == text
    assert row.cells.get(TURN_CELL) == turn
    assert row.attention is Attention.NONE
    assert not row.attention_reasons


def test_blocked_with_session() -> None:
    held = _assessment(dependency_blocked=True, action=SessionAction.HOLD)
    row = _row(
        _facts(sessions=_sessions(_part(held)), blocked_by_open=1),
        _ctx(settings=ON, blockers=(BLOCKER,)),
    )
    assert row.next_action == "on hold: blocked by #2"
    assert row.attention is Attention.NONE


def test_duplicate_sessions_are_dark_red() -> None:
    sessions = _sessions(_part(), _part(folder="C:/w/repo_1b"))
    row = _row(_facts(sessions=sessions))
    assert row.next_action == "close the extra sessions"
    assert row.attention is Attention.DARK_RED
    assert "2+ sessions for this issue" in row.attention_reasons


def test_to_be_deleted_sessions_do_not_count_as_duplicates() -> None:
    sessions = _sessions(_part(), _part(folder="C:/w/repo_1b", tbd=True))
    row = _row(_facts(sessions=sessions))
    assert row.next_action == "continue in VS Code"
    assert row.attention is Attention.NONE


def test_sessions_error_comes_first() -> None:
    sessions = _sessions(_part(), _part(folder="C:/w/repo_1b"), error="locked")
    row = _row(_facts(sessions=sessions, blocked_by_open=1))
    assert row.next_action == "retrying — see tooltip"
    assert row.attention is Attention.YELLOW
    assert "sessions error: locked" in row.why


@pytest.mark.parametrize(
    "summary",
    [{}, {SESSIONS_SUMMARY: Fact(1, NOW, error="locked")}],
    ids=["never succeeded", "in error"],
)
def test_launch_row_while_sessions_unknown(
    summary: dict[PartKey[Any], Fact[Any]],
) -> None:
    row = _row(_facts(), _ctx(kind="create", global_facts=summary))
    assert row.next_action == "retrying — see tooltip"
    assert row.attention is Attention.YELLOW
    assert "sessions unknown" in row.why
