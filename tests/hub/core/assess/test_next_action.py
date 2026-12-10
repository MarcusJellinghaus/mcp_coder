"""Tests for hub.core.assess.next_action: ``NextActionContributor``."""

from __future__ import annotations

import copy
from collections.abc import Sequence
from dataclasses import dataclass, replace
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
from mcp_coder.hub.core.assess.jenkins_mismatch import (
    LAUNCH_BOT_OFF,
    JenkinsMismatchContributor,
)
from mcp_coder.hub.core.assess.kept_merged import KeptMergedContributor
from mcp_coder.hub.core.assess.next_action import (
    MISSING_OFF_WHY,
    REANALYSIS_WHY,
    WAITS_FOR_BOT_WHY,
    NextActionContributor,
)
from mcp_coder.hub.core.assess.pr_cell import PrCellContributor
from mcp_coder.hub.core.assess.priority import PriorityContributor
from mcp_coder.hub.core.assess.relations import RelationsContributor
from mcp_coder.hub.core.assess.status import StatusContributor
from mcp_coder.hub.core.assess.tasks import TasksContributor
from mcp_coder.hub.core.assess.unowned import UNOWNED_REASON, UnownedContributor
from mcp_coder.hub.core.columns.basic import NEXT_ACTION_COLUMN
from mcp_coder.hub.core.cycles.interactive_launch import (
    LAUNCH_CAPACITY,
    LaunchCapacity,
)
from mcp_coder.hub.core.labels import LabelCatalogue, catalogue_from_config
from mcp_coder.hub.core.model import (
    AssessContext,
    Attention,
    Fact,
    IssueKey,
    LinkIndex,
    PartKey,
    RowFacts,
    RowView,
)
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.sessions import (
    SESSIONS,
    SESSIONS_SUMMARY,
    SessionPart,
)
from mcp_coder.workflows.vscodeclaude.types import (
    Decision,
    DirtyReason,
    IssueState,
    LivenessRule,
    LivenessVerdict,
    SessionAction,
    SessionAssessment,
    StatusRow,
    StatusRowKind,
    Transition,
)
from tests.hub.catalogue_config import CATALOGUE_CONFIG
from tests.hub.conftest import (
    DEFAULT_REPO,
    NOW,
    FnContributor,
    make_context,
    make_issue,
    make_row_facts,
)
from tests.hub.session_fixtures import make_assessment, make_session

KEY: IssueKey = (DEFAULT_REPO, 1)
S01B = "status-01b:analysed-awaiting-blocker"
S02 = "status-02:awaiting-planning"
S03 = "status-03:planning"
S04 = "status-04:plan-review"
S10 = "status-10:pr-created"
S99 = "status-99:merged"
BUSY = "status-0x:busy"
SUMMARY_OK: dict[PartKey[Any], Fact[Any]] = {SESSIONS_SUMMARY: Fact(1, NOW)}
ON = Settings(
    {"launch": {"interactive": True}, "repos": {"repo": {"interactive": True}}}
)
OFF = Settings({})
BOT_ON = Settings({"launch": {"bot": True}, "repos": {"repo": {"bot": True}}})
BLOCKER: IssueKey = (DEFAULT_REPO, 2)
OTHER_BLOCKER: IssueKey = ("owner/x", 5)


def _catalogue() -> LabelCatalogue:
    """Fixture catalogue plus a merged, a ``status-10`` and a step-less bot status."""
    config = copy.deepcopy(CATALOGUE_CONFIG)
    config["workflow_labels"].extend(
        [
            {
                "internal_id": "pr_created",
                "name": S10,
                "color": "aaaaaa",
                "description": "PR created",
                "category": "human_action",
            },
            {
                "internal_id": "merged",
                "name": S99,
                "color": "0e8a16",
                "description": "Merged",
                "category": "human_action",
            },
            {
                "internal_id": "busy",
                "name": BUSY,
                "color": "bbbbbb",
                "description": "Bot busy without a known step",
                "category": "bot_busy",
            },
        ]
    )
    return catalogue_from_config(config)


CATALOGUE = _catalogue()


def _assessment(  # pylint: disable=too-many-arguments
    *,
    active: bool = False,
    git: str = "Clean",
    action: SessionAction = SessionAction.SKIP,
    reason: str = "",
    is_open: bool = True,
    eligible: bool = True,
    stale: bool = False,
    dependency_blocked: bool = False,
    dirty_reason: DirtyReason | None = None,
) -> SessionAssessment:
    base = make_assessment("C:/w/repo_1")
    return replace(
        base,
        verdict=(
            base.verdict
            if active
            else LivenessVerdict(active=False, rule=LivenessRule.NO_MATCH)
        ),
        issue_state=IssueState(
            is_open=is_open,
            is_stale=stale,
            is_blocked=False,
            is_unassigned=False,
            is_eligible=eligible,
            stale_target="status-01:created" if stale else None,
            dependency_blocked=dependency_blocked,
        ),
        transition=Transition(flipped_to_inactive=False, prior_last_active=True),
        decision=Decision(action=action, reason=reason, destructive=False),
        git_status=git,
        dirty_reason=dirty_reason,
    )


def _part(
    assessment: SessionAssessment | None = None,
    *,
    folder: str = "C:/w/repo_1",
    tbd: bool = False,
) -> SessionPart:
    return SessionPart(
        make_session(1, folder=folder),
        assessment if assessment is not None else _assessment(active=True),
        tbd,
    )


def _sessions(
    *parts: SessionPart, error: str | None = None
) -> Fact[tuple[SessionPart, ...]]:
    return Fact(parts, NOW, error=error)


def _status_row(kind: SessionAction | StatusRowKind, folder: str | None) -> StatusRow:
    return StatusRow(
        repo_full_name=DEFAULT_REPO,
        number=1,
        folder=folder,
        kind=kind,
        status=S04,
        git="-",
        vscode="-",
        action="-",
    )


def _facts(
    labels: Sequence[str] = (S04,),
    *,
    assignees: Sequence[str] = ("me",),
    sessions: Fact[tuple[SessionPart, ...]] | None = None,
    blocked_by_open: int = 0,
) -> RowFacts:
    parts = {SESSIONS.name: sessions} if sessions is not None else {}
    issue = make_issue(1, labels=labels, assignees=assignees)
    issue["blocked_by_open"] = blocked_by_open
    return make_row_facts(issue, parts=parts)


def _ctx(  # pylint: disable=too-many-arguments
    *,
    kind: SessionAction | StatusRowKind | None = None,
    folder: str | None = None,
    settings: Settings = OFF,
    global_facts: dict[PartKey[Any], Fact[Any]] | None = None,
    blockers: tuple[IssueKey, ...] = (),
    no_launch: bool = False,
) -> AssessContext:
    return make_context(
        labels=CATALOGUE,
        status_rows={KEY: _status_row(kind, folder)} if kind is not None else {},
        settings=settings,
        global_facts=SUMMARY_OK if global_facts is None else global_facts,
        links=LinkIndex(open_blockers={KEY: blockers} if blockers else {}),
        options=HubOptions(no_launch=no_launch),
    )


def _row(
    facts: RowFacts,
    ctx: AssessContext | None = None,
    *,
    extra: Sequence[FnContributor] = (),
    selected_by: tuple[str, ...] = ("active",),
) -> RowView:
    return assess_row(
        facts,
        ctx or _ctx(),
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
        ("unowned", 170),
        ("jenkins_cell", 150),
        ("jenkins_mismatch", 200),
        ("epic", 200),
        ("priority", 250),
        ("interactive_session", 310),
        ("awaiting_blocker", 320),
        ("next_action", 330),
        ("kept_merged", 300),
    ]
    assert isinstance(CONTRIBUTORS[0], StatusContributor)
    assert isinstance(CONTRIBUTORS[1], PrCellContributor)
    assert isinstance(CONTRIBUTORS[2], AttentionContributor)
    assert isinstance(CONTRIBUTORS[3], TasksContributor)
    assert isinstance(CONTRIBUTORS[4], HoldContributor)
    assert isinstance(CONTRIBUTORS[5], RelationsContributor)
    assert isinstance(CONTRIBUTORS[6], UnownedContributor)
    assert isinstance(CONTRIBUTORS[7], JenkinsCellContributor)
    assert isinstance(CONTRIBUTORS[8], JenkinsMismatchContributor)
    assert isinstance(CONTRIBUTORS[9], EpicContributor)
    assert isinstance(CONTRIBUTORS[10], PriorityContributor)
    assert isinstance(CONTRIBUTORS[11], InteractiveSessionContributor)
    assert isinstance(CONTRIBUTORS[12], AwaitingBlockerContributor)
    assert isinstance(CONTRIBUTORS[13], NextActionContributor)
    assert isinstance(CONTRIBUTORS[14], KeptMergedContributor)
    assert max(c.order for c in CONTRIBUTORS) == NextActionContributor.order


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
            _assessment(git="Missing", action=SessionAction.REMOVE_MISSING),
            "entry is cleaned up automatically",
            Attention.YELLOW,
            settings=ON,
        ),
        id="missing_on",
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
            "folder will be removed",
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
            "folder will be removed",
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
]


@pytest.mark.parametrize("case", SESSION_CASES)
def test_session_rows(case: SessionCase) -> None:
    ctx = _ctx(settings=case.settings, no_launch=case.no_launch)
    row = _row(_facts(sessions=_sessions(_part(case.assessment))), ctx)
    assert row.next_action == case.text
    assert row.attention is case.attention


@pytest.mark.parametrize(
    ("settings", "has_why"), [(ON, False), (OFF, True)], ids=["on", "off"]
)
def test_missing_why_line(settings: Settings, has_why: bool) -> None:
    missing = _assessment(git="Missing", action=SessionAction.REMOVE_MISSING)
    row = _row(_facts(sessions=_sessions(_part(missing))), _ctx(settings=settings))
    assert row.next_action == "entry is cleaned up automatically"
    assert (MISSING_OFF_WHY in row.why) is has_why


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


@pytest.mark.parametrize(
    "labels", [("status-99:mystery",), (S02, S04)], ids=["unknown", "two"]
)
def test_fix_status_labels(labels: tuple[str, ...]) -> None:
    row = _row(_facts(labels))
    assert row.next_action == "fix status labels"
    assert row.attention is Attention.DARK_RED


def test_held_by_label() -> None:
    row = _row(_facts((S04, "wait")))
    assert row.next_action == "on hold: label wait"
    assert row.attention is Attention.NONE


@pytest.mark.parametrize(
    ("blocker", "text"),
    [
        (BLOCKER, "on hold: blocked by #2"),
        (OTHER_BLOCKER, "on hold: blocked by #5 (owner/x)"),
    ],
    ids=["same repo", "other repo"],
)
def test_held_by_blocker(blocker: IssueKey, text: str) -> None:
    row = _row(_facts(blocked_by_open=1), _ctx(blockers=(blocker,)))
    assert row.next_action == text
    assert REANALYSIS_WHY not in row.why


def test_held_by_blocker_count_only() -> None:
    assert _row(_facts(blocked_by_open=2)).next_action == "on hold: blocked by 2"


def test_held_by_more_than_three_blockers_names_three_and_counts_the_rest() -> None:
    blockers = tuple((DEFAULT_REPO, n) for n in (2, 3, 4, 5, 6))
    row = _row(_facts(blocked_by_open=5), _ctx(blockers=blockers))
    assert row.next_action == "on hold: blocked by #2, #3, #4 +2"


def test_held_by_known_blockers_plus_count_only_remainder() -> None:
    blockers = ((DEFAULT_REPO, 2), (DEFAULT_REPO, 3))
    row = _row(_facts(blocked_by_open=4), _ctx(blockers=blockers))
    assert row.next_action == "on hold: blocked by #2, #3 +2"


def test_held_by_many_known_blockers_plus_remainder_counts_both() -> None:
    blockers = tuple((DEFAULT_REPO, n) for n in (2, 3, 4, 5))
    row = _row(_facts(blocked_by_open=6), _ctx(blockers=blockers))
    assert row.next_action == "on hold: blocked by #2, #3, #4 +3"


def test_awaiting_blocker_held_by_blocker_adds_reanalysis_why() -> None:
    row = _row(_facts((S01B,), blocked_by_open=1), _ctx(blockers=(BLOCKER,)))
    assert row.next_action == "on hold: blocked by #2"
    assert REANALYSIS_WHY in row.why


def test_awaiting_blocker_held_by_label_only_has_no_reanalysis_why() -> None:
    row = _row(_facts((S01B, "wait")))
    assert row.next_action == "on hold: label wait"
    assert REANALYSIS_WHY not in row.why


def test_merged() -> None:
    assert _row(_facts((S99,), assignees=("other",))).next_action == "merged"


@pytest.mark.parametrize(
    ("label", "text"),
    [(S03, "bot: create-plan running"), (BUSY, "bot: running")],
    ids=["with step", "without step"],
)
def test_bot_running(label: str, text: str) -> None:
    assert _row(_facts((label,))).next_action == text


@pytest.mark.parametrize(
    ("settings", "why", "absent"),
    [
        (OFF, LAUNCH_BOT_OFF, WAITS_FOR_BOT_WHY),
        (BOT_ON, WAITS_FOR_BOT_WHY, LAUNCH_BOT_OFF),
    ],
    ids=["launch bot off", "launch bot on"],
)
def test_bot_queued(settings: Settings, why: str, absent: str) -> None:
    row = _row(_facts((S02,)), _ctx(settings=settings))
    assert row.next_action == "bot: queued"
    assert why in row.why
    assert absent not in row.why


def test_bot_queued_names_launch_bot_off_once() -> None:
    def waiting(_facts: RowFacts, _ctx: AssessContext, draft: RowDraft) -> None:
        draft.why.extend(["waiting for an executor", LAUNCH_BOT_OFF])

    row = _row(_facts((S02,)), extra=[FnContributor("jenkins_mismatch", 200, waiting)])
    assert row.next_action == "bot: queued"
    assert row.why.count(LAUNCH_BOT_OFF) == 1


def test_waiting_for_merge_of_another_users_status_10() -> None:
    assert _row(_facts((S10,), assignees=("alice",))).next_action == (
        "waiting for merge"
    )


@pytest.mark.parametrize(
    ("kind", "text", "attention"),
    [
        ("needs_branch", "link a branch", Attention.YELLOW),
        (
            "create_untrusted",
            "your turn: review only (untrusted body)",
            Attention.YELLOW,
        ),
    ],
)
def test_launch_row_kinds(kind: StatusRowKind, text: str, attention: Attention) -> None:
    row = _row(_facts(), _ctx(kind=kind))
    assert row.next_action == text
    assert row.attention is attention


@pytest.mark.parametrize(
    ("settings", "capacity", "text"),
    [
        (ON, None, "your turn: /x — session starts"),
        (ON, LaunchCapacity(3, 3), "queued: no free session slot"),
        (OFF, None, "your turn: /x"),
    ],
    ids=["on", "queued", "off"],
)
def test_create(settings: Settings, capacity: LaunchCapacity | None, text: str) -> None:
    global_facts = dict(SUMMARY_OK)
    if capacity is not None:
        global_facts[LAUNCH_CAPACITY] = Fact(capacity, NOW)
    row = _row(
        _facts(), _ctx(kind="create", settings=settings, global_facts=global_facts)
    )
    assert row.next_action == text
    assert row.attention is Attention.NONE


def test_assign_to_a_human() -> None:
    row = _row(_facts(assignees=()))
    assert row.next_action == "assign to a human"
    assert row.attention is Attention.YELLOW
    assert UNOWNED_REASON in row.attention_reasons
    assert _row(_facts((), assignees=())).next_action == "assign to a human"


@pytest.mark.parametrize(
    ("labels", "text"), [((S04,), "your turn: /x"), ((), "your turn")]
)
def test_your_turn(labels: tuple[str, ...], text: str) -> None:
    assert _row(_facts(labels)).next_action == text


def test_waiting_for_others() -> None:
    row = _row(_facts(assignees=["alice", "bob"]))
    assert row.next_action == "waiting for @alice, @bob"


def test_context_rows_get_no_next_action() -> None:
    row = _row(_facts(sessions=_sessions(_part())), selected_by=("all_open",))
    assert row.context is True
    assert row.next_action == ""
    assert row.why == ()


def test_why_lines() -> None:
    part = _part()
    row = _row(_facts(sessions=_sessions(part)))
    assert list(row.why) == part.assessment.to_explain().splitlines()


def test_next_action_tooltip_has_no_session_lines() -> None:
    row = _row(_facts(sessions=_sessions(_part())))
    tooltip = NEXT_ACTION_COLUMN.tooltip(row)
    assert tooltip is not None
    assert "Folder:" not in tooltip
    assert "VS Code:" not in tooltip
