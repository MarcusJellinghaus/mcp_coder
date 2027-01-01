"""Tests for the ``launch_bot`` cycle's dispatch records: log lines and replacement issues."""

from __future__ import annotations

import logging
import threading
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta

import pytest

from mcp_coder.config.label_config import LabelCatalogue
from mcp_coder.hub.core.cycles import launch_bot
from mcp_coder.hub.core.cycles.base import CycleContext
from mcp_coder.hub.core.cycles.bot_summary import BotSummary
from mcp_coder.hub.core.cycles.launch_bot import (
    CYCLE_NAME,
    LaunchBotCycle,
)
from mcp_coder.hub.core.model import Fact, IssueKey, RepoName, RepoState
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.results import CycleResult, SourceResult
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.state import EngineState
from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.mcp_workspace_github import GitHubRateLimitError, IssueData
from mcp_coder.workflows.coordinator.core import DispatchResult
from mcp_coder.workflows.coordinator.cycle import (
    DispatchCycleResult,
    DispatchRecord,
)
from tests.hub.builders import (
    make_issue,
    make_registry,
    make_snapshot,
)
from tests.hub.core.cycles.conftest import (
    FakeClientFactory,
    FakeDispatch,
    _failed,
    _summary,
)
from tests.hub.core.cycles.conftest import (
    bot_messages as _messages,
)

EARLIER = datetime(2026, 1, 1, 11, 0, tzinfo=UTC)
LATER = EARLIER + timedelta(minutes=5)
S01B = "status-01b:analysed-awaiting-blocker"
S02 = "status-02:awaiting-planning"
S03 = "status-03:planning"
S04 = "status-04:plan-review"


def _key(n: int) -> IssueKey:
    return ("owner/a", n)


def _issue(n: int, *labels: str) -> IssueData:
    return make_issue(n, repo="owner/a", labels=labels)


def _dispatched(
    n: int, result: DispatchResult = DispatchResult.STARTED
) -> DispatchRecord:
    return DispatchRecord("dispatch", "owner/a", n, result, S02, S03)


def _parked(n: int) -> DispatchRecord:
    return DispatchRecord("park", "owner/a", n, None, S02, S01B)


def _issue_ctx(
    issues: Mapping[IssueKey, IssueData], repos: Sequence[str] = ("a",)
) -> CycleContext:
    return CycleContext(
        repos=tuple(RepoName(r) for r in repos),
        registry=make_registry(*repos),
        options=HubOptions(),
        settings=Settings({}),
        snapshot=make_snapshot(
            issues=dict(issues),
            repos={RepoName("a"): RepoState(last_fetched=EARLIER)},
        ),
        stop=threading.Event(),
        requested=True,
    )


def _run(
    records: Sequence[DispatchRecord],
    issues: Mapping[IssueKey, IssueData],
    *outcomes: DispatchCycleResult | Exception,
    repos: Sequence[str] = ("a",),
) -> CycleResult:
    dispatch = FakeDispatch(*outcomes, records=records)
    return LaunchBotCycle(dispatch, FakeClientFactory()).run(_issue_ctx(issues, repos))


def _labels(result: CycleResult, n: int) -> list[str]:
    value = result.issues[_key(n)].value
    assert value is not None
    return value["labels"]


@pytest.mark.usefixtures("config_errors")
def test_started_replaces_the_label_without_touching_the_snapshot() -> None:
    issue = _issue(1, "bug", S02)
    labels_before = issue["labels"]
    issues = {_key(1): issue}
    result = _run([_dispatched(1)], issues)
    fact = result.issues[_key(1)]
    assert _labels(result, 1) == ["bug", S03]
    assert fact.value is not issue
    assert fact.fetched_at == EARLIER
    assert issues == {_key(1): issue}
    assert issue["labels"] is labels_before
    assert labels_before == ["bug", S02]


@pytest.mark.usefixtures("config_errors")
@pytest.mark.parametrize(
    ("dispatch_result", "labels"),
    [
        (DispatchResult.NOT_STARTED, [S03]),
        (DispatchResult.STARTED_LABEL_NOT_UPDATED, None),
    ],
)
def test_other_dispatch_results(
    dispatch_result: DispatchResult, labels: list[str] | None
) -> None:
    result = _run([_dispatched(1, dispatch_result)], {_key(1): _issue(1, S02)})
    if labels is None:
        assert result.issues == {}
    else:
        assert _labels(result, 1) == labels


@pytest.mark.usefixtures("config_errors")
def test_park_record_swaps_the_promotion_target_for_its_blocked_label() -> None:
    result = _run([_parked(4)], {_key(4): _issue(4, "bug", S02)})
    assert _labels(result, 4) == ["bug", S01B]
    assert result.issues[_key(4)].fetched_at == EARLIER


@pytest.mark.usefixtures("config_errors")
def test_park_then_dispatch_of_one_issue_apply_in_sequence(
    bot_log: pytest.LogCaptureFixture,
) -> None:
    result = _run([_parked(1), _dispatched(1)], {_key(1): _issue(1, S02)})
    assert _labels(result, 1) == [S01B]
    assert _messages(bot_log) == [
        (logging.INFO, f"owner/a#1 parked: {S01B}"),
        (logging.INFO, "owner/a#1 started: create-plan"),
        (logging.INFO, "0 started"),
    ]


@pytest.mark.usefixtures("config_errors")
def test_unknown_issue_or_label_gets_no_replacement_but_a_line(
    bot_log: pytest.LogCaptureFixture,
) -> None:
    records = [_dispatched(9), _parked(9), _dispatched(2), _parked(2)]
    result = _run(records, {_key(2): _issue(2, S04)})
    assert result.issues == {}
    assert _messages(bot_log) == [
        (logging.INFO, "owner/a#9 started: create-plan"),
        (logging.INFO, f"owner/a#9 parked: {S01B}"),
        (logging.INFO, "owner/a#2 started: create-plan"),
        (logging.INFO, f"owner/a#2 parked: {S01B}"),
        (logging.INFO, "0 started"),
    ]


@pytest.mark.usefixtures("config_errors")
def test_record_lines_text_and_level(bot_log: pytest.LogCaptureFixture) -> None:
    records = [
        _dispatched(1),
        _dispatched(2, DispatchResult.NOT_STARTED),
        _dispatched(3, DispatchResult.STARTED_LABEL_NOT_UPDATED),
        _parked(4),
    ]
    issues = {_key(n): _issue(n, S02) for n in (1, 2, 3, 4)}
    _run(records, issues)
    assert _messages(bot_log) == [
        (logging.INFO, "owner/a#1 started: create-plan"),
        (logging.WARNING, "owner/a#2 not_started: create-plan"),
        (logging.WARNING, "owner/a#3 started_label_not_updated: create-plan"),
        (logging.INFO, f"owner/a#4 parked: {S01B}"),
        (logging.INFO, "0 started"),
    ]


@pytest.mark.usefixtures("config_errors")
def test_raising_dispatch_still_logs_the_collected_records(
    bot_log: pytest.LogCaptureFixture,
) -> None:
    with pytest.raises(RuntimeError, match="boom"):
        _run([_dispatched(1)], {_key(1): _issue(1, S02)}, RuntimeError("boom"))
    assert _messages(bot_log) == [(logging.INFO, "owner/a#1 started: create-plan")]


@pytest.mark.usefixtures("config_errors")
def test_rate_limit_after_a_record_keeps_the_replacement() -> None:
    error = GitHubRateLimitError("limit", reset_at=None)
    result = _run([_dispatched(1)], {_key(1): _issue(1, S02)}, error)
    assert result.rate_limit is error
    assert _summary(result) == BotSummary("rate_limited")
    assert _labels(result, 1) == [S03]


@pytest.mark.usefixtures("config_errors")
@pytest.mark.parametrize(
    ("records", "repos", "expected"),
    [
        ([_dispatched(1)], ("a",), {1: [S03]}),
        ([_parked(1), _parked(2)], ("a", "b"), {1: [S01B], 2: [S01B]}),
    ],
    ids=["dispatch-then-recheck-error", "park-then-capacity-error-of-b"],
)
def test_jenkins_error_after_records_keeps_the_replacements(
    records: list[DispatchRecord],
    repos: tuple[str, ...],
    expected: dict[int, list[str]],
) -> None:
    issues = {_key(n): _issue(n, S02) for n in (1, 2)}
    result = _run(records, issues, JenkinsError("down"), repos=repos)
    assert _summary(result) == _failed("down")
    assert {key[1] for key in result.issues} == set(expected)
    for n, labels in expected.items():
        assert _labels(result, n) == labels


@pytest.mark.usefixtures("config_errors")
def test_broken_labels_config_keeps_the_failed_summary_and_replacements(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken() -> LabelCatalogue:
        raise ValueError("'workflow_labels' must be a list")

    monkeypatch.setattr(launch_bot, "load_label_catalogue", broken)
    # Issue 2 still waits at a pickup label: the waiting rule needs the config.
    issues = {_key(n): _issue(n, S02) for n in (1, 2)}
    result = _run([_dispatched(1)], issues, JenkinsError("down"))
    assert _summary(result) == _failed("down")
    assert set(result.issues) == {_key(1)}
    assert _labels(result, 1) == [S03]


@pytest.mark.usefixtures("config_errors")
def test_replacement_merges_and_the_next_poll_wins() -> None:
    registry: RepoRegistry = make_registry("a")
    state = EngineState(sources=["issue_cache"], cycles=[CYCLE_NAME])
    polled = SourceResult(issues={_key(1): Fact(_issue(1, S02), EARLIER)})
    state.merge("issue_cache", polled, registry=registry, replace_globals=False)
    result = _run([_dispatched(1)], {_key(1): _issue(1, S02)})
    state.merge(CYCLE_NAME, result, registry=registry, replace_globals=True)
    merged = state.view().issues[_key(1)].value
    assert merged is not None and merged["labels"] == [S03]
    later = SourceResult(issues={_key(1): Fact(_issue(1, S04), LATER)})
    state.merge("issue_cache", later, registry=registry, replace_globals=False)
    merged = state.view().issues[_key(1)].value
    assert merged is not None and merged["labels"] == [S04]
