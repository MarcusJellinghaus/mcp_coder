"""Tests for hub.core.assess.next_action: the Turn glyph of each next action."""

from __future__ import annotations

from dataclasses import dataclass, replace

import pytest

from mcp_coder.hub.core.assess.next_action import (
    TURN_BOT,
    TURN_BOT_WAIT,
    TURN_CELL,
    TURN_DONE,
    TURN_HOLD,
    TURN_ME,
    TURN_OTHERS,
)
from mcp_coder.hub.core.cycles.interactive_launch import (
    LAUNCH_CAPACITY,
    LaunchCapacity,
)
from mcp_coder.hub.core.model import AssessContext, Fact, LinkIndex, RowFacts
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.issue_cache import LAUNCH_PREVIEW, LaunchPreview
from mcp_coder.workflows.vscodeclaude.types import (
    DirtyReason,
    SessionAction,
    SessionAssessment,
)
from tests.hub.builders import DEFAULT_REPO, NOW, make_context, make_issue
from tests.hub.core.assess.next_action_rows import (
    BLOCKER,
    BOT_ON,
    BUSY,
    CATALOGUE,
    KEY,
    OFF,
    ON,
    PR_GREEN,
    S02,
    S03,
    S04,
    S10,
    S11Q,
    S99,
    S99F,
    SUMMARY_OK,
    _assessment,
    _ctx,
    _facts,
    _part,
    _row,
    _sessions,
)


@dataclass(frozen=True)
class TurnCase:
    """A row's facts and context, and the next action and turn it gets."""

    facts: RowFacts
    ctx: AssessContext
    text: str
    turn: str | None


def _session_case(
    assessment: SessionAssessment,
    text: str,
    turn: str,
    *,
    settings: Settings = OFF,
    preview: LaunchPreview | None = None,
) -> TurnCase:
    """Return a case of a row with one live session."""
    facts = _facts(sessions=_sessions(_part(assessment)))
    global_facts = dict(SUMMARY_OK)
    if preview is not None:
        global_facts[LAUNCH_PREVIEW] = Fact(preview, NOW)
    return TurnCase(
        facts, _ctx(settings=settings, global_facts=global_facts), text, turn
    )


def _closed_issue(
    git: str = "Clean", reason: str = "", dirty_reason: DirtyReason | None = None
) -> SessionAssessment:
    """Return a closed session of a closed, no longer eligible issue."""
    return _assessment(
        git=git, reason=reason, dirty_reason=dirty_reason, is_open=False, eligible=False
    )


def _epic_ctx(progress: tuple[int, int]) -> AssessContext:
    links = LinkIndex(is_parent=frozenset({KEY}), progress={KEY: progress})
    return make_context(labels=CATALOGUE, global_facts=SUMMARY_OK, links=links)


def _create_ctx(capacity: LaunchCapacity | None) -> AssessContext:
    global_facts = dict(SUMMARY_OK)
    if capacity is not None:
        global_facts[LAUNCH_CAPACITY] = Fact(capacity, NOW)
    return _ctx(kind="create", settings=ON, global_facts=global_facts)


CONFLICT = replace(PR_GREEN, mergeable_state="dirty")
BLOCKED = replace(PR_GREEN, mergeable_state="blocked")

CASES = [
    pytest.param(
        TurnCase(
            _facts(sessions=_sessions(_part(), error="locked")),
            _ctx(),
            "retrying — see tooltip",
            None,
        ),
        id="retrying",
    ),
    pytest.param(
        TurnCase(
            _facts(sessions=_sessions(_part(), _part(folder="C:/w/repo_1b"))),
            _ctx(),
            "close the extra sessions",
            TURN_ME,
        ),
        id="extra sessions",
    ),
    pytest.param(
        _session_case(
            _assessment(
                active=True, git="Missing", action=SessionAction.INVESTIGATE_ZOMBIE
            ),
            "close the stray VS Code window",
            TURN_ME,
        ),
        id="stray window",
    ),
    pytest.param(
        _session_case(
            _assessment(active=True, action=SessionAction.KEEP_ACTIVE),
            "continue in VS Code",
            TURN_ME,
        ),
        id="continue",
    ),
    pytest.param(
        _session_case(
            _assessment(git="Dirty", reason="dirty"),
            "double-click Session to reopen",
            TURN_ME,
        ),
        id="reopen",
    ),
    pytest.param(
        _session_case(
            _closed_issue(git="Dirty", reason="dirty"),
            "commit/push or discard changes",
            TURN_ME,
        ),
        id="uncommitted",
    ),
    pytest.param(
        _session_case(
            _closed_issue(git="Dirty", reason="dirty", dirty_reason="unpushed"),
            "push or drop local commits/stash",
            TURN_ME,
        ),
        id="unpushed",
    ),
    pytest.param(
        _session_case(_closed_issue(), "remove folder (right-click)", TURN_ME),
        id="remove folder",
    ),
    pytest.param(
        _session_case(
            _closed_issue(
                git="Error", reason="unverified git status (Error), non-empty"
            ),
            "session skipped: unverified git status (Error), non-empty",
            TURN_ME,
        ),
        id="session skipped",
    ),
    pytest.param(
        _session_case(
            _assessment(git="Missing", action=SessionAction.REMOVE_MISSING),
            "new session starts shortly",
            TURN_BOT_WAIT,
            settings=ON,
            preview=LaunchPreview(eligible=((DEFAULT_REPO, make_issue(1)),)),
        ),
        id="folder gone, restart",
    ),
    pytest.param(
        _session_case(
            _closed_issue(git="Missing"),
            "nothing to do — removed shortly",
            TURN_DONE,
            settings=ON,
        ),
        id="folder gone, removed",
    ),
    pytest.param(
        _session_case(
            _assessment(git="Missing", action=SessionAction.REMOVE_MISSING),
            "nothing to do — removed when Launch interactive is on",
            TURN_DONE,
        ),
        id="folder gone, off",
    ),
    pytest.param(
        _session_case(
            _closed_issue(), "folder removed after 5 min closed", TURN_DONE, settings=ON
        ),
        id="folder removed",
    ),
    pytest.param(
        _session_case(
            _assessment(), "reopens automatically", TURN_BOT_WAIT, settings=ON
        ),
        id="reopens automatically",
    ),
    pytest.param(
        TurnCase(
            _facts(
                sessions=_sessions(
                    _part(
                        _assessment(dependency_blocked=True, action=SessionAction.HOLD)
                    )
                ),
                blocked_by_open=1,
            ),
            _ctx(settings=ON, blockers=(BLOCKER,)),
            "on hold: blocked by #2",
            TURN_HOLD,
        ),
        id="session on hold",
    ),
    pytest.param(
        TurnCase(_facts((S04, "wait")), _ctx(), "on hold: label wait", TURN_HOLD),
        id="status on hold",
    ),
    pytest.param(
        TurnCase(_facts((S02, S04)), _ctx(), "fix status labels", TURN_ME),
        id="fix status labels",
    ),
    pytest.param(
        TurnCase(_facts(()), _ctx(), "no status label — add status-01", TURN_ME),
        id="no status label",
    ),
    pytest.param(
        TurnCase(_facts(("Epic", S04)), _epic_ctx((5, 5)), "close the epic", TURN_ME),
        id="close the epic",
    ),
    pytest.param(
        TurnCase(_facts(("Epic", S04)), _epic_ctx((2, 5)), "—", TURN_DONE),
        id="no action",
    ),
    pytest.param(
        TurnCase(
            _facts((S10,), pr=CONFLICT),
            _ctx(settings=BOT_ON),
            "bot will resolve merge conflict",
            TURN_BOT_WAIT,
        ),
        id="bot will",
    ),
    pytest.param(
        TurnCase(
            _facts((S10,), pr=CONFLICT),
            _ctx(settings=OFF),
            "resolve merge conflict — Launch bot is off",
            TURN_ME,
        ),
        id="launch bot off",
    ),
    pytest.param(
        TurnCase(
            _facts((S10,), pr=replace(PR_GREEN, trusted_feedback=True)),
            _ctx(),
            "review follow-up needed",
            TURN_ME,
        ),
        id="review follow-up",
    ),
    pytest.param(
        TurnCase(
            _facts((S10,), pr=replace(PR_GREEN, mergeable_state="behind")),
            _ctx(),
            "behind base — update branch",
            TURN_ME,
        ),
        id="behind base",
    ),
    pytest.param(
        TurnCase(_facts((S10,), pr=PR_GREEN), _ctx(), "ready to merge", TURN_ME),
        id="ready to merge",
    ),
    pytest.param(
        TurnCase(_facts((S99F,), pr=PR_GREEN), _ctx(), "ready to merge", TURN_ME),
        id="merge failed, ready to merge",
    ),
    pytest.param(
        TurnCase(
            _facts((S10,), assignees=("alice",), pr=BLOCKED),
            _ctx(),
            "waiting for merge",
            TURN_DONE,
        ),
        id="waiting for merge",
    ),
    pytest.param(
        TurnCase(_facts((S11Q,)), _ctx(), "your turn: answer or approve", TURN_ME),
        id="issue your turn",
    ),
    pytest.param(
        TurnCase(
            _facts((S11Q,), assignees=("alice",)),
            _ctx(),
            "waiting for @alice",
            TURN_OTHERS,
        ),
        id="issue your turn, other",
    ),
    pytest.param(
        TurnCase(_facts((S99,), assignees=("other",)), _ctx(), "merged", TURN_DONE),
        id="merged",
    ),
    pytest.param(
        TurnCase(_facts((S03,)), _ctx(), "bot: create-plan running", TURN_BOT),
        id="bot running",
    ),
    pytest.param(
        TurnCase(_facts((BUSY,)), _ctx(), "bot: running", TURN_BOT),
        id="bot running without step",
    ),
    pytest.param(
        TurnCase(_facts((S02,)), _ctx(), "bot: queued", TURN_BOT_WAIT),
        id="bot queued",
    ),
    pytest.param(
        TurnCase(_facts(), _ctx(kind="needs_branch"), "link a branch", TURN_ME),
        id="link a branch",
    ),
    pytest.param(
        TurnCase(
            _facts(),
            _ctx(kind="create_untrusted"),
            "your turn: review only (untrusted body)",
            TURN_ME,
        ),
        id="untrusted body",
    ),
    pytest.param(
        TurnCase(
            _facts(), _create_ctx(None), "your turn: /x — session starts", TURN_ME
        ),
        id="session starts",
    ),
    pytest.param(
        TurnCase(
            _facts(),
            _create_ctx(LaunchCapacity(3, 3)),
            "queued: no free session slot",
            TURN_BOT_WAIT,
        ),
        id="queued",
    ),
    pytest.param(
        TurnCase(_facts(), _ctx(kind="create"), "your turn: /x", TURN_ME),
        id="create, launch off",
    ),
    pytest.param(
        TurnCase(_facts(assignees=()), _ctx(), "assign to a human", TURN_ME),
        id="assign to a human",
    ),
    pytest.param(
        TurnCase(_facts(), _ctx(), "your turn: /x", TURN_ME),
        id="your turn",
    ),
    pytest.param(
        TurnCase(
            _facts(assignees=("alice",)), _ctx(), "waiting for @alice", TURN_OTHERS
        ),
        id="waiting for others",
    ),
]


@pytest.mark.parametrize("case", CASES)
def test_turn(case: TurnCase) -> None:
    row = _row(case.facts, case.ctx)
    assert row.next_action == case.text
    assert row.cells.get(TURN_CELL) == case.turn


def test_held_context_row_gets_hold_turn_and_no_next_action() -> None:
    row = _row(_facts((S04, "wait")), selected_by=("all_open",))
    assert row.context is True
    assert row.next_action == ""
    assert row.cells.get(TURN_CELL) == TURN_HOLD


def test_unheld_context_row_gets_no_turn() -> None:
    row = _row(_facts(), selected_by=("all_open",))
    assert row.context is True
    assert row.cells.get(TURN_CELL) is None
