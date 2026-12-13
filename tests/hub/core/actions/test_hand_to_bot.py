"""Tests for hub.core.actions.hand_to_bot: the hand-to-bot row actions."""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.config.label_config import get_labels_config_path, load_labels_config
from mcp_coder.hub.core.actions import ACTIONS, hand_to_bot
from mcp_coder.hub.core.actions.base import Action, ActionContext, applicable_actions
from mcp_coder.hub.core.actions.hand_to_bot import (
    BUSY_MESSAGE,
    HAND_TO_BOT_CI,
    HAND_TO_BOT_CONFLICT,
    START_REVIEW_FOLLOW_UP,
)
from mcp_coder.hub.core.assess.interactive_session import SESSION_CELL, SessionCell
from mcp_coder.hub.core.assess.pr_cell import PR_CELL, PrCell
from mcp_coder.hub.core.engine_actions import action_error
from mcp_coder.hub.core.labels import StatusInfo, catalogue_from_config
from mcp_coder.hub.core.memory import RowMemory
from mcp_coder.hub.core.model import CellMap, RowView
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.settings import Settings
from mcp_coder.mcp_workspace_github import GitHubRateLimitError, IssueData
from mcp_coder.workflows.coordinator.dispatch_lock import (
    DispatchLockError,
    LockState,
)
from tests.hub.builders import make_issue, make_registry, make_row, make_snapshot

REAL = catalogue_from_config(load_labels_config(get_labels_config_path()))
KEY = ("owner/repo", 1)
PR_CREATED = "status-10:pr-created"
CONFLICT = "status-71:merge-conflict"
FAILING_CI = "status-81:failing-ci"
REVIEW = "status-91:pr-review-comments"

_ABSENT: Any = object()

TARGETS: dict[str, Action] = {
    "merge_conflict": HAND_TO_BOT_CONFLICT,
    "failing_ci": HAND_TO_BOT_CI,
    "pr_review_comments": START_REVIEW_FOLLOW_UP,
}
ALL = tuple(TARGETS.values())


def _status(internal_id: str) -> StatusInfo:
    return next(s for s in REAL.statuses.values() if s.internal_id == internal_id)


def _session(no_launch: bool = False) -> SessionCell:
    return SessionCell(
        folder=None,
        git=None,
        active=None,
        to_be_deleted=False,
        session_count=0,
        kind=None,
        no_launch=no_launch,
        capacity=None,
        open_mode=None,
        can_delete=False,
    )


def _row(
    target: str | None = "merge_conflict",
    *,
    status_id: str = "pr_created",
    bot_on: bool = True,
    pr: PrCell | None = _ABSENT,
    session: SessionCell | None = _ABSENT,
    **overrides: Any,
) -> RowView:
    cells: dict[str, object] = {}
    pr_value = (
        PrCell(number=7, escalation_target=target, bot_on=bot_on)
        if pr is _ABSENT
        else pr
    )
    session_value = _session() if session is _ABSENT else session
    if pr_value is not None:
        cells[PR_CELL.name] = pr_value
    if session_value is not None:
        cells[SESSION_CELL.name] = session_value
    return make_row(status=_status(status_id), cells=CellMap(cells), **overrides)


def _ctx(row: RowView, *, options: HubOptions | None = None) -> ActionContext:
    return ActionContext(
        options=options or HubOptions(),
        settings=Settings({}),
        registry=make_registry("repo"),
        snapshot=make_snapshot(rows=[row]),
        repo=None,
    )


class FakeManager:  # pylint: disable=too-few-public-methods
    """Stands in for ``IssueManager``; records its keyword arguments."""

    def __init__(self, **kwargs: Any) -> None:
        self.kwargs = kwargs


@dataclass
class FakeHandOver:
    """Scripted lock, re-read and PR-health check patched into the module."""

    acquired: bool = True
    lock_error: Exception | None = None
    fresh: IssueData | Exception | None = field(
        default_factory=lambda: make_issue(1, labels=["bug", PR_CREATED])
    )
    escalated: dict[int, str] | Exception = field(default_factory=lambda: {1: CONFLICT})
    lock_calls: list[tuple[Path, str]] = field(default_factory=list)
    refresh_calls: list[tuple[Any, Any, int]] = field(default_factory=list)
    check_calls: list[tuple[str, dict[str, str], list[IssueData]]] = field(
        default_factory=list
    )
    held_during: list[bool] = field(default_factory=list)
    _held: bool = False

    @contextlib.contextmanager
    def dispatch_lock(self, path: Path, owner: str) -> Iterator[LockState]:
        """Record the call; raise or yield the scripted lock state."""
        self.lock_calls.append((path, owner))
        if self.lock_error is not None:
            raise self.lock_error
        self._held = self.acquired
        try:
            yield LockState(self.acquired, None)
        finally:
            self._held = False

    def refresh(self, repo_identifier: Any, manager: Any, number: int) -> Any:
        """Record the call; return or raise the scripted issue."""
        self.refresh_calls.append((repo_identifier, manager, number))
        self.held_during.append(self._held)
        if isinstance(self.fresh, Exception):
            raise self.fresh
        return self.fresh

    def check(
        self, repo_name: str, repo_config: dict[str, str], issues: list[IssueData]
    ) -> dict[int, str]:
        """Record the call; return or raise the scripted escalation."""
        self.check_calls.append((repo_name, repo_config, issues))
        self.held_during.append(self._held)
        if isinstance(self.escalated, Exception):
            raise self.escalated
        return self.escalated


@pytest.fixture(name="fake")
def fixture_fake(monkeypatch: pytest.MonkeyPatch) -> FakeHandOver:
    """The scripted hand-over chain."""
    fake = FakeHandOver()
    monkeypatch.setattr(hand_to_bot, "dispatch_lock", fake.dispatch_lock)
    monkeypatch.setattr(hand_to_bot, "dispatch_lock_path", lambda: Path("x.lock"))
    monkeypatch.setattr(hand_to_bot, "refresh_issue_in_cache", fake.refresh)
    monkeypatch.setattr(hand_to_bot, "IssueManager", FakeManager)
    monkeypatch.setattr(hand_to_bot, "check_pr_health", fake.check)
    return fake


# ------------------------------------------------------------------ applies


@pytest.mark.parametrize("target", list(TARGETS))
def test_exactly_the_matching_action_applies(target: str) -> None:
    row = _row(target)
    applying = [a for a in ALL if a.applies(row, None, make_snapshot())]
    assert applying == [TARGETS[target]]


@pytest.mark.parametrize(
    "row",
    [
        pytest.param(_row(held=True), id="held"),
        pytest.param(_row(status_id="merge_failed"), id="other-status"),
        pytest.param(_row(kind="pr"), id="pr-row"),
        pytest.param(_row(stale=frozenset({"pr_health"})), id="pr-health-stale"),
        pytest.param(_row(session=_session(no_launch=True)), id="no-launch"),
        pytest.param(_row(session=None), id="no-session-cell"),
        pytest.param(_row(None), id="no-target"),
        pytest.param(_row(pr=None), id="no-pr-cell"),
        pytest.param(make_row(), id="no-status"),
    ],
)
def test_no_action_applies(row: RowView) -> None:
    assert not [a for a in ALL if a.applies(row, None, make_snapshot())]


def test_applies_false_without_row() -> None:
    assert not [a for a in ALL if a.applies(None, None, make_snapshot())]


def test_menu_lists_hand_to_bot_after_merge() -> None:
    row = _row("failing_ci")
    actions = applicable_actions(
        ACTIONS, row=row, repo=None, snapshot=make_snapshot(rows=[row]), scope="row"
    )
    assert HAND_TO_BOT_CI in actions
    assert HAND_TO_BOT_CONFLICT not in actions


# ------------------------------------------------------------------ confirm


@pytest.mark.parametrize(
    ("target", "text"),
    [
        (
            "merge_conflict",
            f"Change #1 from {PR_CREATED} to {CONFLICT}? The bot then rebases the"
            " branch and resolves the conflict (status-72 while it runs).",
        ),
        (
            "failing_ci",
            f"Change #1 from {PR_CREATED} to {FAILING_CI}? The bot then runs the"
            " CI fix loop (status-82 while it runs).",
        ),
        (
            "pr_review_comments",
            f"Change #1 from {PR_CREATED} to {REVIEW}? This is your step: Launch"
            " interactive opens a session with /pr_comment_triage.",
        ),
    ],
)
def test_confirm_texts(target: str, text: str) -> None:
    action = TARGETS[target]
    assert action.confirm is not None
    assert action.confirm(_row(target)) == text


BOT_OFF = (
    " Launch bot is off for repo: only the scheduled coordinator job picks this up."
)


@pytest.mark.parametrize("target", ["merge_conflict", "failing_ci"])
def test_confirm_names_bot_off_for_bot_targets(target: str) -> None:
    action = TARGETS[target]
    assert action.confirm is not None
    on = action.confirm(_row(target, bot_on=True))
    off = action.confirm(_row(target, bot_on=False))
    assert on is not None
    assert off == on + BOT_OFF


def test_confirm_review_has_no_bot_off_sentence() -> None:
    assert START_REVIEW_FOLLOW_UP.confirm is not None
    on = START_REVIEW_FOLLOW_UP.confirm(_row("pr_review_comments", bot_on=True))
    off = START_REVIEW_FOLLOW_UP.confirm(_row("pr_review_comments", bot_on=False))
    assert on == off


def test_confirm_without_row() -> None:
    assert HAND_TO_BOT_CONFLICT.confirm is not None
    assert HAND_TO_BOT_CONFLICT.confirm(None) is None


# ---------------------------------------------------------------------- run


def test_run_refused_under_no_launch(fake: FakeHandOver) -> None:
    row = _row()
    result = HAND_TO_BOT_CONFLICT.run(
        _ctx(row, options=HubOptions(no_launch=True)), row
    )
    assert result.ok is False
    assert "--no-launch" in result.message
    assert not fake.lock_calls


def test_run_not_applying_hands_nothing(fake: FakeHandOver) -> None:
    row = _row("failing_ci")
    assert HAND_TO_BOT_CONFLICT.run(_ctx(row), row).ok is False
    assert HAND_TO_BOT_CONFLICT.run(_ctx(row), None).ok is False
    assert not fake.lock_calls


def test_run_busy_lock_reads_nothing(fake: FakeHandOver) -> None:
    fake.acquired = False
    row = _row()
    result = HAND_TO_BOT_CONFLICT.run(_ctx(row), row)
    assert result.ok is False
    assert result.message == BUSY_MESSAGE
    assert fake.lock_calls == [(Path("x.lock"), "hub")]
    assert not fake.refresh_calls
    assert not fake.check_calls
    assert not result.issues


def test_run_lock_error_is_not_ok(fake: FakeHandOver) -> None:
    fake.lock_error = DispatchLockError("cannot open")
    row = _row()
    result = HAND_TO_BOT_CONFLICT.run(_ctx(row), row)
    assert result.ok is False
    assert result.message == "hand to bot failed: cannot open"
    assert not fake.refresh_calls
    assert not result.issues


def test_run_other_error_propagates(fake: FakeHandOver) -> None:
    fake.fresh = RuntimeError("boom")
    row = _row()
    with pytest.raises(RuntimeError, match="boom"):
        HAND_TO_BOT_CONFLICT.run(_ctx(row), row)
    assert not fake.check_calls


def test_run_gone_issue_is_removed(fake: FakeHandOver) -> None:
    fake.fresh = None
    row = _row()
    result = HAND_TO_BOT_CONFLICT.run(_ctx(row), row)
    assert result.ok is False
    assert result.removed_issues == frozenset({KEY})
    assert not fake.check_calls


def test_run_no_longer_status_10_changes_nothing(fake: FakeHandOver) -> None:
    fresh = make_issue(1, labels=[CONFLICT])
    fake.fresh = fresh
    row = _row()
    result = HAND_TO_BOT_CONFLICT.run(_ctx(row), row)
    assert result.ok is False
    assert result.message == "#1 is no longer status-10 — not changed"
    assert not fake.check_calls
    assert result.issues[KEY].value == fresh


def test_run_nothing_escalated(fake: FakeHandOver) -> None:
    fake.escalated = {}
    row = _row()
    result = HAND_TO_BOT_CONFLICT.run(_ctx(row), row)
    assert result.ok is False
    assert result.message == "nothing escalated — see hub.log"
    fact = result.issues[KEY]
    assert fact.value is not None
    assert fact.value["labels"] == ["bug", PR_CREATED]
    assert result.force == {"pr_health": frozenset({KEY})}
    assert result.refresh == {"pr_health": False}


def test_run_rate_limit_is_not_ok_with_fresh_issue(fake: FakeHandOver) -> None:
    fake.escalated = GitHubRateLimitError("limit", reset_at=None)
    row = _row()
    result = HAND_TO_BOT_CONFLICT.run(_ctx(row), row)
    assert result.ok is False
    assert result.message == "GitHub rate limit, reset time unknown"
    fact = result.issues[KEY]
    assert fact.value is not None
    assert fact.value["labels"] == ["bug", PR_CREATED]


def test_run_rate_limit_message_names_the_reset_time(fake: FakeHandOver) -> None:
    reset = datetime(2026, 12, 13, 14, 35, tzinfo=UTC)
    error = GitHubRateLimitError("limit", reset_at=reset)
    fake.escalated = error
    row = _row()
    result = HAND_TO_BOT_CONFLICT.run(_ctx(row), row)
    assert result.ok is False
    assert result.message == "GitHub rate limit, resets at 14:35 UTC"
    assert result.message == action_error(error)


def test_run_success_replaces_label_inside_the_lock(fake: FakeHandOver) -> None:
    row = _row()
    result = HAND_TO_BOT_CONFLICT.run(_ctx(row), row)

    assert result.ok is True
    assert result.message == f"#1 → {CONFLICT}"
    repo_identifier, manager, number = fake.refresh_calls[0]
    assert repo_identifier.full_name == "owner/repo"
    assert manager.kwargs == {"repo_url": "https://github.com/owner/repo"}
    assert number == 1
    name, config, issues = fake.check_calls[0]
    assert name == "repo"
    assert config == {"repo_url": "https://github.com/owner/repo"}
    assert [issue["number"] for issue in issues] == [1]
    assert fake.held_during == [True, True]
    fact = result.issues[KEY]
    assert fact.value is not None
    assert fact.value["labels"] == ["bug", CONFLICT]
    assert result.memory[KEY](RowMemory()).refreshed_at == fact.fetched_at
    assert result.force == {"pr_health": frozenset({KEY})}
    assert result.refresh == {"pr_health": False}


def test_run_message_names_the_label_actually_written(fake: FakeHandOver) -> None:
    fake.escalated = {1: FAILING_CI}
    row = _row()
    result = HAND_TO_BOT_CONFLICT.run(_ctx(row), row)
    assert result.ok is True
    assert result.message == f"#1 → {FAILING_CI}"
    fact = result.issues[KEY]
    assert fact.value is not None
    assert fact.value["labels"] == ["bug", FAILING_CI]


# -------------------------------------------------------------- registration


@pytest.mark.parametrize("action", ALL, ids=lambda a: a.id)
def test_actions_registered_and_long_running(action: Action) -> None:
    assert action in ACTIONS
    assert action.long_running is True
    assert action.scope == "row"
    assert action.busy_label == "handing over…"
    assert action.confirm is not None


def test_registered_after_merge() -> None:
    ids = [action.id for action in ACTIONS]
    merge = ids.index("merge")
    assert ids[merge + 1 : merge + 4] == [a.id for a in ALL]
