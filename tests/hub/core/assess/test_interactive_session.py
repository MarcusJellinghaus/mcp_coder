"""Tests for hub.core.assess.interactive_session: ``InteractiveSessionContributor``."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from mcp_coder.config.label_config import Category
from mcp_coder.hub.core.actions.sessions import REOPEN_SESSION
from mcp_coder.hub.core.assess.base import RowDraft
from mcp_coder.hub.core.assess.hold import BlockerHold
from mcp_coder.hub.core.assess.interactive_session import (
    NO_LAUNCH_REFUSAL,
    SESSION_CELL,
    InteractiveSessionContributor,
    SessionCell,
)
from mcp_coder.hub.core.cycles.interactive_launch import (
    LAUNCH_CAPACITY,
    LAUNCH_OUTCOMES,
    LaunchCapacity,
)
from mcp_coder.hub.core.links import IssueRef
from mcp_coder.hub.core.model import AssessContext, CellMap, Fact, PartKey, RowFacts
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.sessions import (
    SESSIONS,
    SESSIONS_SUMMARY,
    SessionPart,
)
from mcp_coder.workflows.vscodeclaude.types import (
    DirtyReason,
    LaunchOutcome,
    LivenessRule,
    LivenessVerdict,
    SessionAction,
    StatusRow,
    StatusRowKind,
)
from tests.hub.builders import (
    DEFAULT_REPO,
    NOW,
    make_context,
    make_issue,
    make_row,
    make_row_facts,
)
from tests.hub.session_fixtures import make_assessment, make_session

KEY = (DEFAULT_REPO, 1)
SUMMARY_OK: dict[PartKey[Any], Fact[Any]] = {SESSIONS_SUMMARY: Fact(1, NOW)}
TOGGLES_ON = Settings(
    {"launch": {"interactive": True}, "repos": {"repo": {"interactive": True}}}
)
LAUNCHES = "launches shortly"


def _part(
    folder: str = "C:/w/repo_1",
    *,
    active: bool = True,
    tbd: bool = False,
    git: str = "Clean",
    is_open: bool = True,
    dirty_reason: DirtyReason | None = None,
) -> SessionPart:
    assessment = replace(
        make_assessment(folder, is_open=is_open),
        git_status=git,
        dirty_reason=dirty_reason,
    )
    if not active:
        assessment = replace(
            assessment,
            verdict=LivenessVerdict(active=False, rule=LivenessRule.NO_MATCH),
        )
    return SessionPart(make_session(1, folder=folder), assessment, tbd)


def _status_row(kind: SessionAction | StatusRowKind) -> StatusRow:
    return StatusRow(
        repo_full_name=DEFAULT_REPO,
        number=1,
        folder=None,
        kind=kind,
        status="status-04:plan-review",
        git="-",
        vscode="-",
        action="-",
    )


def _facts(
    *parts: SessionPart,
    state: str = "open",
    sessions_error: str | None = None,
    outcomes: tuple[LaunchOutcome, ...] | None = None,
) -> RowFacts:
    facts: dict[str, Fact[Any]] = {}
    if parts or sessions_error is not None:
        facts[SESSIONS.name] = Fact(parts, NOW, error=sessions_error)
    if outcomes is not None:
        facts[LAUNCH_OUTCOMES.name] = Fact(outcomes, NOW)
    return make_row_facts(make_issue(1, state=state), parts=facts)


def _ctx(
    kind: SessionAction | StatusRowKind | None = None,
    *,
    global_facts: dict[PartKey[Any], Fact[Any]] | None = None,
    settings: Settings | None = None,
    no_launch: bool = False,
) -> AssessContext:
    return make_context(
        status_rows={KEY: _status_row(kind)} if kind is not None else {},
        global_facts=SUMMARY_OK if global_facts is None else global_facts,
        settings=settings if settings is not None else Settings({}),
        options=HubOptions(no_launch=no_launch),
    )


def _run(
    facts: RowFacts, ctx: AssessContext, *, category: Category | None = None
) -> tuple[SessionCell, list[str]]:
    draft = RowDraft(category=category)
    InteractiveSessionContributor().contribute(facts, ctx, draft)
    cell = draft.cells[SESSION_CELL.name]
    assert isinstance(cell, SessionCell)
    return cell, draft.why


def _skipped(reason: str) -> LaunchOutcome:
    return LaunchOutcome(DEFAULT_REPO, 1, "skipped", reason, NOW)


@pytest.mark.parametrize("kind", ["create", "create_untrusted"])
def test_no_session_launch_row(kind: StatusRowKind) -> None:
    cell, _ = _run(_facts(), _ctx(kind))
    assert cell.open_mode == "launch"
    assert cell.can_delete is False
    assert cell.kind == kind
    assert cell.session_count == 0
    assert cell.folder is None


@pytest.mark.parametrize("kind", [None, "needs_branch", "awaiting_merge"])
def test_no_session_intervention(kind: StatusRowKind | None) -> None:
    cell, _ = _run(_facts(), _ctx(kind))
    assert cell.open_mode == "intervention"
    assert cell.can_delete is False


def test_no_session_bot_busy() -> None:
    cell, _ = _run(_facts(), _ctx(), category="bot_busy")
    assert cell.open_mode is None


@pytest.mark.parametrize("kind", [None, "create"])
def test_no_session_closed_issue(kind: StatusRowKind | None) -> None:
    cell, _ = _run(_facts(state="closed"), _ctx(kind))
    assert cell.open_mode is None


def test_one_active_session() -> None:
    cell, _ = _run(_facts(_part()), _ctx(SessionAction.KEEP_ACTIVE))
    assert cell.open_mode == "show"
    assert cell.can_delete is False
    assert cell.active is True
    assert cell.kind == "keep_active"


def test_active_session_of_closed_issue_is_shown() -> None:
    cell, _ = _run(_facts(_part(), state="closed"), _ctx(SessionAction.KEEP_ACTIVE))
    assert cell.open_mode == "show"
    assert cell.active is True


def test_active_session_under_no_launch_is_shown() -> None:
    cell, _ = _run(_facts(_part()), _ctx(SessionAction.KEEP_ACTIVE, no_launch=True))
    assert cell.open_mode == "show"
    assert cell.can_delete is False


def test_active_live_session_beside_to_be_deleted_is_shown() -> None:
    parts = (_part(), _part("C:/w/repo_1b", active=False, tbd=True))
    cell, _ = _run(_facts(*parts), _ctx())
    assert cell.open_mode == "show"
    assert cell.folder == "C:/w/repo_1"


def test_one_inactive_session() -> None:
    cell, _ = _run(_facts(_part(active=False)), _ctx(SessionAction.RESTART))
    assert cell.open_mode == "reopen"
    assert cell.refusal is None
    assert cell.can_delete is True
    assert cell.folder == "C:/w/repo_1"
    assert cell.git == "Clean"
    assert cell.active is False
    assert cell.session_count == 1
    assert cell.to_be_deleted is False


@pytest.mark.parametrize(
    ("signals", "offered"),
    [
        ({}, True),
        ({"setup_match": True}, False),
        ({"pid_alive": True}, False),
        ({"cmdline_match": True}, False),
    ],
    ids=["window only", "setup process", "pid", "cmdline"],
)
def test_force_delete_of_a_remembered_window(
    signals: dict[str, Any], offered: bool
) -> None:
    part = _part()
    remembered = replace(part.assessment.signals, window_remembered=True, **signals)
    part = replace(part, assessment=replace(part.assessment, signals=remembered))
    cell, _ = _run(_facts(part), _ctx(SessionAction.KEEP_ACTIVE))
    assert cell.can_delete is offered
    assert cell.open_mode == "show"


@pytest.mark.parametrize(
    "parts",
    [
        (_part(), _part("C:/w/repo_1b")),
        (_part(active=False, tbd=True),),
    ],
    ids=["two", "only to_be_deleted"],
)
def test_duplicate_or_to_be_deleted(parts: tuple[SessionPart, ...]) -> None:
    cell, _ = _run(_facts(*parts), _ctx())
    assert cell.open_mode is None
    assert cell.can_delete is False
    assert cell.folder is None
    assert cell.git is None
    assert cell.session_count == len(parts)


def test_one_live_plus_to_be_deleted_uses_the_live_session() -> None:
    parts = (
        _part(active=False, git="Dirty"),
        _part("C:/w/repo_1b", active=False, tbd=True),
    )
    cell, _ = _run(_facts(*parts), _ctx())
    assert cell.text == "dirty"
    assert cell.folder == "C:/w/repo_1"
    assert cell.git == "Dirty"
    assert cell.refusal is None
    assert cell.open_mode == "reopen"
    assert cell.can_delete is False
    assert cell.session_count == 2


def test_reopen_beside_to_be_deleted_confirms_the_live_folder() -> None:
    parts = (
        _part(active=False),
        _part("C:/w/repo_1b", active=False, tbd=True),
    )
    cell, _ = _run(_facts(*parts), _ctx())
    assert cell.open_mode == "reopen"
    assert cell.folder == "C:/w/repo_1"
    assert cell.git == "Clean"
    assert REOPEN_SESSION.confirm is not None
    text = REOPEN_SESSION.confirm(make_row(cells=CellMap({SESSION_CELL.name: cell})))
    assert text is not None
    assert "Folder: C:/w/repo_1 ·" in text
    assert "repo_1b" not in text
    assert "Git: None" not in text


def test_to_be_deleted_flag() -> None:
    cell, _ = _run(_facts(_part(tbd=True)), _ctx())
    assert cell.to_be_deleted is True


@pytest.mark.parametrize(
    "parts",
    [(), (_part(active=False),)],
    ids=["no session", "inactive"],
)
def test_no_launch(parts: tuple[SessionPart, ...]) -> None:
    cell, _ = _run(_facts(*parts), _ctx("create", no_launch=True))
    assert cell.open_mode is None
    assert cell.can_delete is False
    assert cell.no_launch is True


@pytest.mark.parametrize(
    ("global_facts", "sessions_error"),
    [
        ({}, None),
        ({SESSIONS_SUMMARY: Fact(1, NOW, error="locked")}, None),
        (SUMMARY_OK, "locked"),
    ],
    ids=["summary missing", "summary errored", "row errored"],
)
@pytest.mark.parametrize("active", [True, False])
def test_sessions_unknown(
    global_facts: dict[PartKey[Any], Fact[Any]],
    sessions_error: str | None,
    active: bool,
) -> None:
    facts = _facts(_part(active=active), sessions_error=sessions_error)
    cell, _ = _run(facts, _ctx(global_facts=global_facts))
    assert cell.open_mode is None
    assert cell.can_delete is False


def test_sessions_unknown_without_session() -> None:
    cell, _ = _run(_facts(), _ctx("create", global_facts={}))
    assert cell.open_mode is None


@pytest.mark.parametrize(
    "capacity", [None, LaunchCapacity(2, 3)], ids=["unknown", "below max"]
)
def test_launches_next_cycle(capacity: LaunchCapacity | None) -> None:
    global_facts = dict(SUMMARY_OK)
    if capacity is not None:
        global_facts[LAUNCH_CAPACITY] = Fact(capacity, NOW)
    cell, why = _run(
        _facts(), _ctx("create", global_facts=global_facts, settings=TOGGLES_ON)
    )
    assert why == [LAUNCHES]
    assert cell.capacity == capacity


def test_one_free_slot_for_several_create_rows_promises_no_launch() -> None:
    global_facts = dict(SUMMARY_OK)
    global_facts[LAUNCH_CAPACITY] = Fact(LaunchCapacity(2, 3), NOW)
    status_rows = {
        (DEFAULT_REPO, number): _status_row("create")._replace(number=number)
        for number in (1, 2, 3)
    }
    ctx = make_context(
        status_rows=status_rows,
        global_facts=global_facts,
        settings=TOGGLES_ON,
    )
    _, why = _run(_facts(), ctx)
    assert LAUNCHES not in why
    assert why == ["queued: 1 free session slot(s) for 3 eligible issues"]


def test_full_capacity_queues_the_launch_row() -> None:
    global_facts = dict(SUMMARY_OK)
    global_facts[LAUNCH_CAPACITY] = Fact(LaunchCapacity(3, 3), NOW)
    _, why = _run(
        _facts(), _ctx("create", global_facts=global_facts, settings=TOGGLES_ON)
    )
    assert why == ["queued: no free session slot (3/3 sessions)"]


@pytest.mark.parametrize(
    ("settings", "no_launch", "capacity"),
    [
        (TOGGLES_ON, False, LaunchCapacity(3, 3)),
        (Settings({"repos": {"repo": {"interactive": True}}}), False, None),
        (
            Settings(
                {
                    "launch": {"interactive": True},
                    "repos": {"repo": {"interactive": False}},
                }
            ),
            False,
            None,
        ),
        (
            Settings(
                {
                    "launch": {"interactive": True},
                    "repos": {"repo": {"interactive": True, "show": False}},
                }
            ),
            False,
            None,
        ),
        (TOGGLES_ON, True, None),
    ],
    ids=["at capacity", "global off", "repo off", "hidden", "no-launch"],
)
def test_no_launches_next_cycle(
    settings: Settings, no_launch: bool, capacity: LaunchCapacity | None
) -> None:
    global_facts = dict(SUMMARY_OK)
    if capacity is not None:
        global_facts[LAUNCH_CAPACITY] = Fact(capacity, NOW)
    ctx = _ctx(
        "create", global_facts=global_facts, settings=settings, no_launch=no_launch
    )
    _, why = _run(_facts(), ctx)
    assert LAUNCHES not in why


def test_launch_interactive_when_the_repo_is_enabled() -> None:
    cell, _ = _run(_facts(), _ctx("create", settings=TOGGLES_ON))
    assert cell.launch_interactive is True


@pytest.mark.parametrize(
    ("settings", "no_launch"),
    [
        (TOGGLES_ON, True),
        (
            Settings(
                {
                    "launch": {"interactive": True},
                    "repos": {"repo": {"interactive": False}},
                }
            ),
            False,
        ),
        (Settings({}), False),
    ],
    ids=["no-launch", "repo off", "global off"],
)
def test_no_launch_interactive(settings: Settings, no_launch: bool) -> None:
    cell, _ = _run(_facts(), _ctx("create", settings=settings, no_launch=no_launch))
    assert cell.launch_interactive is False


def test_queued_at_full_capacity() -> None:
    global_facts = dict(SUMMARY_OK)
    global_facts[LAUNCH_CAPACITY] = Fact(LaunchCapacity(3, 3), NOW)
    cell, _ = _run(
        _facts(), _ctx("create", global_facts=global_facts, settings=TOGGLES_ON)
    )
    assert cell.queued is True


@pytest.mark.parametrize(
    "capacity", [None, LaunchCapacity(2, 3)], ids=["unknown", "free slot"]
)
def test_not_queued_with_free_slots(capacity: LaunchCapacity | None) -> None:
    global_facts = dict(SUMMARY_OK)
    if capacity is not None:
        global_facts[LAUNCH_CAPACITY] = Fact(capacity, NOW)
    cell, _ = _run(
        _facts(), _ctx("create", global_facts=global_facts, settings=TOGGLES_ON)
    )
    assert cell.queued is False


def test_not_queued_without_launch_interactive() -> None:
    global_facts = dict(SUMMARY_OK)
    global_facts[LAUNCH_CAPACITY] = Fact(LaunchCapacity(3, 3), NOW)
    cell, _ = _run(_facts(), _ctx("create", global_facts=global_facts))
    assert cell.queued is False


def test_no_launches_next_cycle_for_other_modes() -> None:
    _, why = _run(_facts(), _ctx(settings=TOGGLES_ON))
    assert why == []


def test_skipped_reasons_with_toggle_on() -> None:
    outcomes = (
        _skipped("not eligible"),
        LaunchOutcome(DEFAULT_REPO, 1, "started", "", NOW),
        _skipped("no branch"),
    )
    _, why = _run(
        _facts(_part(), outcomes=outcomes),
        _ctx(SessionAction.KEEP_ACTIVE, settings=TOGGLES_ON),
    )
    assert why == ["skipped: not eligible", "skipped: no branch"]


def test_skipped_reasons_hidden_with_toggle_off() -> None:
    _, why = _run(_facts(outcomes=(_skipped("not eligible"),)), _ctx("create"))
    assert why == []


def test_runs_for_context_rows() -> None:
    draft = RowDraft(context=True)
    InteractiveSessionContributor().contribute(_facts(), _ctx("create"), draft)
    cell = draft.cells[SESSION_CELL.name]
    assert isinstance(cell, SessionCell)
    assert cell.open_mode == "launch"
    assert draft.next_action == ""


@pytest.mark.parametrize(
    ("parts", "text"),
    [
        ((), ""),
        ((_part(),), "▶ open"),
        ((_part(git="Dirty"),), "▶ open"),
        ((_part(active=False),), "closed"),
        ((_part(active=False, git="Dirty"),), "dirty"),
        ((_part(active=False, git="Missing"),), "folder gone"),
        ((_part(), _part("C:/w/repo_1b", active=False)), "2 sessions"),
        ((_part(active=False, tbd=True),), "deleting"),
        (
            (_part(tbd=True), _part("C:/w/repo_1b", active=False, tbd=True)),
            "deleting",
        ),
    ],
    ids=[
        "none",
        "open",
        "active dirty",
        "closed",
        "dirty",
        "folder gone",
        "two",
        "deleting",
        "all deleting",
    ],
)
def test_session_text(parts: tuple[SessionPart, ...], text: str) -> None:
    cell, _ = _run(_facts(*parts), _ctx())
    assert cell.text == text
    assert cell.known is True


@pytest.mark.parametrize(
    ("global_facts", "sessions_error"),
    [({}, None), (SUMMARY_OK, "locked")],
    ids=["summary missing", "row errored"],
)
def test_session_text_unknown(
    global_facts: dict[PartKey[Any], Fact[Any]], sessions_error: str | None
) -> None:
    facts = _facts(_part(), sessions_error=sessions_error)
    cell, _ = _run(facts, _ctx(global_facts=global_facts))
    assert cell.text == "?"
    assert cell.known is False


def test_lines_of_the_live_session_read_the_status_row() -> None:
    row = _status_row(SessionAction.KEEP_ACTIVE)._replace(
        folder="C:/w/repo_1", git="Clean", vscode="Running (title)"
    )
    ctx = make_context(status_rows={KEY: row}, global_facts=SUMMARY_OK)
    cell, _ = _run(_facts(_part()), ctx)
    assert cell.lines == (
        "Folder: C:/w/repo_1",
        "Git: Clean",
        "VS Code: Running (title)",
    )


def test_lines_without_status_row_use_the_verdict() -> None:
    parts = (
        _part(active=False, git="Dirty"),
        _part("C:/w/repo_1b", tbd=True),
    )
    cell, _ = _run(_facts(*parts), _ctx())
    assert cell.lines == (
        "Folder: C:/w/repo_1",
        "Git: Dirty",
        "VS Code: closed",
        "Folder: C:/w/repo_1b (to be deleted)",
        "Git: Clean",
        "VS Code: open",
    )


@pytest.mark.parametrize(
    ("signals", "git", "text", "suffix"),
    [
        ({"windows_uncheckable": True}, "Clean", "remove by hand", "remove by hand"),
        (
            {"windows_uncheckable": True, "window_check": "cant_tell"},
            "Clean",
            "deleting",
            "to be deleted",
        ),
        ({"windows_uncheckable": True}, "Missing", "deleting", "to be deleted"),
        ({}, "Clean", "deleting", "to be deleted"),
    ],
    ids=["can't check windows", "macOS can't tell", "folder gone", "checkable"],
)
def test_queued_folder_announces_only_a_delete_that_happens(
    signals: dict[str, Any], git: str, text: str, suffix: str
) -> None:
    part = _part(active=False, tbd=True, git=git)
    changed = replace(part.assessment.signals, **signals)
    part = replace(part, assessment=replace(part.assessment, signals=changed))
    cell, _ = _run(_facts(part), _ctx())
    assert cell.text == text
    assert cell.lines[0] == f"Folder: C:/w/repo_1 ({suffix})"


def test_dirty_reason_reaches_the_cell_and_the_git_line() -> None:
    part = _part(active=False, git="Dirty", dirty_reason="stash")
    cell, _ = _run(_facts(part), _ctx())
    assert cell.dirty_reason == "stash"
    assert "Git: Dirty (stashed changes)" in cell.lines


def test_clean_session_has_no_dirty_reason() -> None:
    cell, _ = _run(_facts(_part(active=False)), _ctx())
    assert cell.dirty_reason is None
    assert "Git: Clean" in cell.lines


def test_no_dirty_reason_without_a_sole_session() -> None:
    parts = (
        _part(active=False, git="Dirty", dirty_reason="unpushed"),
        _part("C:/w/repo_1b", active=False, git="Dirty", dirty_reason="unpushed"),
    )
    cell, _ = _run(_facts(*parts), _ctx())
    assert cell.dirty_reason is None
    assert cell.lines.count("Git: Dirty (unpushed commits)") == 2


def test_no_lines_without_session() -> None:
    cell, _ = _run(_facts(), _ctx("create"))
    assert cell.lines == ()


def test_refusal_of_a_closed_session() -> None:
    cell, _ = _run(_facts(_part(active=False, is_open=False)), _ctx())
    assert cell.text == "closed"
    assert cell.refusal == "issue closed"
    assert cell.open_mode is None


@pytest.mark.parametrize("git", ["Clean", "Dirty"])
def test_closed_eligible_session_reopens(git: str) -> None:
    cell, _ = _run(_facts(_part(active=False, git=git)), _ctx())
    assert cell.open_mode == "reopen"


def test_closed_session_under_no_launch_is_refused() -> None:
    """Under --no-launch the refusal explains why a double-click does nothing."""
    cell, _ = _run(_facts(_part(active=False)), _ctx(no_launch=True))
    assert cell.open_mode is None
    assert cell.refusal == NO_LAUNCH_REFUSAL


def test_issue_refusal_wins_over_no_launch() -> None:
    cell, _ = _run(_facts(_part(active=False, is_open=False)), _ctx(no_launch=True))
    assert cell.refusal == "issue closed"


def test_active_session_under_no_launch_has_no_refusal() -> None:
    cell, _ = _run(_facts(_part()), _ctx(no_launch=True))
    assert cell.refusal is None


def test_refusal_names_the_open_blockers() -> None:
    part = _part(active=False)
    blocked = replace(
        part.assessment,
        issue_state=replace(part.assessment.issue_state, dependency_blocked=True),
    )
    draft = RowDraft()
    draft.hold_reasons.append(
        BlockerHold("blocked by #1588", ref=IssueRef((DEFAULT_REPO, 1588), "open"))
    )
    InteractiveSessionContributor().contribute(
        _facts(replace(part, assessment=blocked)), _ctx(), draft
    )
    cell = draft.cells[SESSION_CELL.name]
    assert isinstance(cell, SessionCell)
    assert cell.refusal == "on hold: blocked by #1588"
    assert cell.open_mode is None


def test_missing_folder_does_not_reopen() -> None:
    cell, _ = _run(_facts(_part(active=False, git="Missing")), _ctx())
    assert cell.open_mode is None
    assert cell.refusal == "folder missing"


@pytest.mark.parametrize(
    "parts",
    [
        (_part(),),
        (_part(active=False),),
        (_part(active=False), _part("C:/w/repo_1b", active=False)),
        (_part(active=False, tbd=True),),
    ],
    ids=["active", "reopenable", "two", "only to_be_deleted"],
)
def test_no_refusal(parts: tuple[SessionPart, ...]) -> None:
    cell, _ = _run(_facts(*parts), _ctx())
    assert cell.refusal is None


def test_context_rows_get_the_session_text() -> None:
    draft = RowDraft(context=True)
    facts = _facts(_part(active=False, git="Dirty"))
    InteractiveSessionContributor().contribute(facts, _ctx(), draft)
    cell = draft.cells[SESSION_CELL.name]
    assert isinstance(cell, SessionCell)
    assert cell.text == "dirty"
    assert cell.lines[0] == "Folder: C:/w/repo_1"
