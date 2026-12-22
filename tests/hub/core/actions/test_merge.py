"""Tests for hub.core.actions.merge: the ``merge`` row action."""

from __future__ import annotations

import dataclasses
import logging
import threading
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any, cast

import pytest

from mcp_coder.config.label_config import get_labels_config_path, load_labels_config
from mcp_coder.hub.core.actions import ACTIONS
from mcp_coder.hub.core.actions import merge as merge_action
from mcp_coder.hub.core.actions.base import Action, ActionContext
from mcp_coder.hub.core.actions.merge import MERGE
from mcp_coder.hub.core.assess.base import assess_row
from mcp_coder.hub.core.assess.interactive_session import SESSION_CELL, SessionCell
from mcp_coder.hub.core.assess.pr_cell import PR_CELL, PrCell, PrCellContributor
from mcp_coder.hub.core.assess.status import StatusContributor
from mcp_coder.hub.core.labels import StatusInfo, catalogue_from_config
from mcp_coder.hub.core.memory import RowMemory
from mcp_coder.hub.core.model import CellMap, Fact, HubSnapshot, RowView
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.results import ActionResult, SourceResult
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.pr_health import PR
from mcp_coder.mcp_workspace_github import GithubException, MergeResult, RepoIdentifier
from mcp_coder.workflow_steps.merge import MergeOutcome
from mcp_coder.workflow_steps.merge_check import MergeAttempt, MergeCheck
from mcp_coder.workflows.pr_health.assess import PrHealth
from tests.hub.builders import (
    NOW,
    issue_facts,
    make_context,
    make_issue,
    make_registry,
    make_repo_ref,
    make_row,
    make_row_facts,
    make_snapshot,
)
from tests.hub.fakes import EngineFactory, FakeSource, SnapshotRecorder, wait_for

REAL = catalogue_from_config(load_labels_config(get_labels_config_path()))
SHA = "0123456789abcdef0123456789abcdef01234567"
KEY = ("owner/repo", 1)
K2 = ("owner/repo", 2)
REPO_URL = "https://github.com/owner/repo"
PR_CREATED = "status-10:pr-created"
MERGE_FAILED = "status-99f:merge-failed"
MERGED = "status-99:merged"
STATUS_LABEL = {"pr_created": PR_CREATED, "merge_failed": MERGE_FAILED}

_ABSENT: Any = object()

GREEN_PR = PrHealth(
    issue_number=1,
    branch="1-x",
    branch_status="linked",
    pr_number=7,
    pr_author="me",
    head_sha=SHA,
    draft=False,
    base_branch="main",
    mergeable_state="clean",
    ci_status="completed",
    ci_conclusion="success",
    author_trusted=True,
    alerts=(),
    alerts_final=True,
    trusted_feedback=False,
    untrusted_feedback=(),
)
"""A merge-ready PR health."""


def _status(internal_id: str) -> StatusInfo:
    return next(s for s in REAL.statuses.values() if s.internal_id == internal_id)


def _pr(**overrides: Any) -> PrCell:
    values: dict[str, Any] = {
        "number": 7,
        "url": f"{REPO_URL}/pull/7",
        "branch": "1-x",
        "head_sha": SHA,
        "base_branch": "main",
        "merge_ready": True,
    }
    values.update(overrides)
    return PrCell(**values)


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
    status_id: str = "pr_created",
    *,
    pr: PrCell | None = _ABSENT,
    session: SessionCell | None = _ABSENT,
    **overrides: Any,
) -> RowView:
    cells: dict[str, object] = {}
    pr_value = _pr() if pr is _ABSENT else pr
    session_value = _session() if session is _ABSENT else session
    if pr_value is not None:
        cells[PR_CELL.name] = pr_value
    if session_value is not None:
        cells[SESSION_CELL.name] = session_value
    return make_row(status=_status(status_id), cells=CellMap(cells), **overrides)


def _ctx(
    row: RowView,
    *,
    labels: list[str] | None = None,
    options: HubOptions | None = None,
    registry: RepoRegistry | None = None,
) -> ActionContext:
    assert row.status is not None
    issue_labels = labels if labels is not None else ["bug", row.status.name]
    return ActionContext(
        options=options or HubOptions(),
        settings=Settings({}),
        registry=registry or make_registry("repo"),
        snapshot=make_snapshot(
            rows=[row], issues={KEY: make_issue(1, labels=issue_labels)}
        ),
        repo=None,
    )


def _result(outcome: str, status: int | None, message: str = "msg") -> MergeResult:
    return cast(
        MergeResult,
        {
            "merged": outcome == "merged",
            "outcome": outcome,
            "sha": None,
            "message": message,
            "status": status,
        },
    )


PR_DATA: dict[str, Any] = {"number": 7, "title": "Fix x", "head_sha": SHA}
MERGED_ATTEMPT = MergeAttempt("merged", _result("merged", 200))
REFUSED = MergeAttempt("refused", _result("refused", 405, "HTTP 405 not mergeable"))


class _FakeMerge:
    """Scripted merge check, attempt and cache patch patched into the action module."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.pr: dict[str, Any] | Exception | None = dict(PR_DATA)
        self.check = MergeCheck()
        self.attempt: MergeAttempt | Exception = MERGED_ATTEMPT
        self.state: str | None = "blocked"
        self.finish_result: tuple[int, bool] = (0, True)
        self.find_calls: list[tuple[Any, ...]] = []
        self.check_calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
        self.merge_calls: list[tuple[Any, ...]] = []
        self.poll_calls: list[tuple[Any, ...]] = []
        self.finish_calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
        self.cache_calls: list[tuple[Any, ...]] = []
        monkeypatch.setattr(merge_action, "find_single_pr", self.find_single_pr)
        monkeypatch.setattr(merge_action, "check_merge", self.check_merge)
        monkeypatch.setattr(merge_action, "squash_merge", self.squash_merge)
        monkeypatch.setattr(merge_action, "poll_mergeable_state", self.poll)
        monkeypatch.setattr(merge_action, "finish_merge_outcome", self.finish)
        monkeypatch.setattr(merge_action, "update_issue_labels_in_cache", self.cache)

    def find_single_pr(self, *args: Any) -> dict[str, Any] | None:
        """Record the lookup; return or raise the scripted PR."""
        self.find_calls.append(args)
        if isinstance(self.pr, Exception):
            raise self.pr
        return self.pr

    def check_merge(self, *args: Any, **kwargs: Any) -> MergeCheck:
        """Record the call; return the scripted check."""
        self.check_calls.append((args, kwargs))
        return self.check

    def squash_merge(self, *args: Any) -> MergeAttempt:
        """Record the call; return or raise the scripted attempt."""
        self.merge_calls.append(args)
        if isinstance(self.attempt, Exception):
            raise self.attempt
        return self.attempt

    def poll(self, *args: Any) -> str | None:
        """Record the poll; return the scripted mergeable state."""
        self.poll_calls.append(args)
        return self.state

    def finish(self, *args: Any, **kwargs: Any) -> tuple[int, bool]:
        """Record the call; return the scripted ``(rc, label_written)``."""
        self.finish_calls.append((args, kwargs))
        return self.finish_result

    def cache(self, *args: Any) -> None:
        """Record the cache patch."""
        self.cache_calls.append(args)


@pytest.fixture(name="fake")
def fixture_fake(monkeypatch: pytest.MonkeyPatch) -> _FakeMerge:
    """The scripted merge chain."""
    return _FakeMerge(monkeypatch)


def _set(**values: Any) -> Callable[[_FakeMerge], None]:
    """Return a script that sets the given fake attributes."""

    def apply(fake: _FakeMerge) -> None:
        for name, value in values.items():
            setattr(fake, name, value)

    return apply


# ------------------------------------------------------------------ applies


@pytest.mark.parametrize("status_id", ["pr_created", "merge_failed"])
def test_applies_for_pr_created_and_merge_failed(status_id: str) -> None:
    assert MERGE.applies(_row(status_id), None, make_snapshot()) is True


@pytest.mark.parametrize(
    "row",
    [
        pytest.param(_row("merged"), id="other-status"),
        pytest.param(_row(pr=_pr(merge_ready=False)), id="not-merge-ready"),
        pytest.param(_row(pr=None), id="no-pr-cell"),
        pytest.param(_row(stale=frozenset({"pr_health"})), id="pr-health-stale"),
        pytest.param(_row(held=True), id="held"),
        pytest.param(_row(session=_session(no_launch=True)), id="no-launch"),
        pytest.param(_row(session=None), id="no-session-cell"),
        pytest.param(make_row(cells=CellMap({PR_CELL.name: _pr()})), id="no-status"),
    ],
)
def test_applies_false(row: RowView) -> None:
    assert MERGE.applies(row, None, make_snapshot()) is False


def test_applies_false_without_row() -> None:
    assert MERGE.applies(None, None, make_snapshot()) is False


def test_applies_false_for_kept_row() -> None:
    """A kept row's cell ignores the leftover merge-ready PR fact."""
    issue = make_issue(1, labels=[PR_CREATED], state="closed")
    facts = make_row_facts(issue, parts={PR.name: Fact(GREEN_PR, NOW)})
    ctx = make_context(labels=REAL, memory={facts.key: RowMemory(last_pr_number=7)})
    kept = assess_row(
        facts,
        ctx,
        [StatusContributor(), PrCellContributor()],
        selected_by=("kept_merged",),
        stale=frozenset(),
    )
    cell = kept.cells.get(PR_CELL)
    assert cell is not None
    assert cell.number == 7
    row = _row(pr=cell, context=True, selected_by=("kept_merged",))
    assert MERGE.applies(row, None, make_snapshot()) is False


def test_applies_and_runs_with_auto_merge_on(fake: _FakeMerge) -> None:
    ref = dataclasses.replace(make_repo_ref("repo"), auto_merge=True)
    row = _row()
    ctx = _ctx(row, registry=RepoRegistry(refs=(ref,)))
    assert MERGE.applies(row, None, ctx.snapshot) is True
    assert MERGE.run(ctx, row).ok is True
    assert len(fake.merge_calls) == 1


def test_action_flags_and_registration() -> None:
    assert MERGE.long_running is True
    assert MERGE.busy_label == "merging…"
    assert MERGE.scope == "row"
    assert MERGE in ACTIONS
    orders = [action.order for action in ACTIONS]
    assert orders.count(MERGE.order) == 1


def test_confirm_names_pr_and_base() -> None:
    assert MERGE.confirm is not None
    assert MERGE.confirm(_row()) == "Squash-merge PR #7 into main?"


def test_confirm_without_base_branch() -> None:
    assert MERGE.confirm is not None
    text = MERGE.confirm(_row(pr=_pr(base_branch=None)))
    assert text == "Squash-merge PR #7 into its base branch?"


# ---------------------------------------------------------------------- run


def test_run_refused_under_no_launch(fake: _FakeMerge) -> None:
    row = _row()
    result = MERGE.run(_ctx(row, options=HubOptions(no_launch=True)), row)
    assert result.ok is False
    assert "--no-launch" in result.message
    assert not fake.merge_calls


def test_run_without_row_or_cell_merges_nothing(fake: _FakeMerge) -> None:
    row = _row()
    assert MERGE.run(_ctx(row), None).ok is False
    no_pr = _row(pr=None)
    result = MERGE.run(_ctx(no_pr), no_pr)
    assert result.ok is False
    assert result.message == "nothing to merge"
    assert not fake.merge_calls


def test_run_calls_merge_chain_with_repo_url_and_verified_sha(
    fake: _FakeMerge,
) -> None:
    row = _row()
    MERGE.run(_ctx(row), row)
    assert fake.find_calls == [(REPO_URL, "1-x")]
    # No CI wait and no mergeable judgement: the hub verified both.
    assert fake.check_calls == [((REPO_URL, "1-x", 7, SHA), {})]
    assert fake.merge_calls == [(REPO_URL, PR_DATA, SHA)]
    assert not fake.poll_calls


@pytest.mark.parametrize("status_id", ["pr_created", "merge_failed"])
def test_run_merged_patches_cache_and_returns_replacement(
    fake: _FakeMerge, status_id: str
) -> None:
    row = _row(status_id)
    old = STATUS_LABEL[status_id]
    result = MERGE.run(_ctx(row), row)

    assert result.ok is True
    assert result.message == "merged PR #7"
    assert result.refresh == {"pr_health": False}
    args, kwargs = fake.finish_calls[0]
    assert args == (REPO_URL, MergeOutcome("merged"))
    assert kwargs == {
        "from_label_id": status_id,
        "issue_number": 1,
        "update_issue_labels": True,
        "post_issue_comments": True,
    }
    assert fake.cache_calls == [
        (RepoIdentifier.from_full_name("owner/repo"), 1, old, MERGED)
    ]
    fact = result.issues[KEY]
    assert fact.value is not None
    assert fact.value["labels"] == ["bug", MERGED]
    memory = result.memory[KEY](RowMemory())
    assert memory.refreshed_at == fact.fetched_at
    assert memory.refreshed_at is not None


def test_run_patches_cache_with_the_actual_old_label(fake: _FakeMerge) -> None:
    row = _row("pr_created")
    result = MERGE.run(_ctx(row, labels=[MERGE_FAILED]), row)
    assert result.ok is True
    assert fake.finish_calls[0][1]["from_label_id"] == "merge_failed"
    assert fake.cache_calls[0][2:] == (MERGE_FAILED, MERGED)
    fact = result.issues[KEY]
    assert fact.value is not None
    assert fact.value["labels"] == [MERGED]


def test_run_patches_cache_when_snapshot_lacks_the_status_label(
    fake: _FakeMerge,
) -> None:
    row = _row("pr_created")
    result = MERGE.run(_ctx(row, labels=["bug"]), row)
    assert result.ok is True
    assert fake.finish_calls[0][1]["from_label_id"] == "pr_created"
    assert fake.cache_calls == [
        (RepoIdentifier.from_full_name("owner/repo"), 1, PR_CREATED, MERGED)
    ]
    fact = result.issues[KEY]
    assert fact.value is not None
    assert fact.value["labels"] == ["bug", MERGED]
    memory = result.memory[KEY](RowMemory())
    assert memory.refreshed_at == fact.fetched_at
    assert memory.refreshed_at is not None


def test_run_merge_failed_reports_the_error(fake: _FakeMerge) -> None:
    fake.attempt = REFUSED
    fake.state = "clean"
    row = _row()
    result = MERGE.run(_ctx(row), row)
    assert len(fake.finish_calls) == 1
    assert result.ok is False
    assert "HTTP 405 not mergeable" in result.message
    assert result.message.startswith("merge failed: ")
    assert fake.cache_calls[0][2:] == (PR_CREATED, MERGE_FAILED)
    fact = result.issues[KEY]
    assert fact.value is not None
    assert fact.value["labels"] == ["bug", MERGE_FAILED]


def test_run_merge_failed_without_error_field(fake: _FakeMerge) -> None:
    fake.attempt = MergeAttempt("error", _result("error", 500, ""))
    row = _row()
    assert MERGE.run(_ctx(row), row).message == "merge failed: see log"
    assert not fake.poll_calls


RESET = datetime(2026, 1, 1, 13, 45, tzinfo=UTC)


@pytest.mark.parametrize(
    ("script", "message"),
    [
        pytest.param(
            _set(check=MergeCheck("pr_changed")),
            "PR changed — not merged",
            id="pr-changed",
        ),
        pytest.param(
            _set(check=MergeCheck("alerts_open")),
            "open code-scanning alert — not merged",
            id="alerts-open",
        ),
        pytest.param(
            _set(check=MergeCheck("alert_check_failed", "boom")),
            "code-scanning alert check failed — not merged",
            id="alert-check-failed",
        ),
        pytest.param(
            _set(check=MergeCheck("rate_limited", rate_limit_reset=RESET)),
            "GitHub rate limit, resets at 13:45 UTC — not merged",
            id="rate-limited-reset",
        ),
        pytest.param(
            _set(attempt=MergeAttempt("rate_limited", _result("error", 429))),
            "GitHub rate limit, reset unknown — not merged",
            id="rate-limited-429",
        ),
        pytest.param(
            _set(attempt=REFUSED, state="dirty"),
            "PR has merge conflicts — not merged",
            id="dirty",
        ),
        pytest.param(
            _set(attempt=REFUSED, state="behind"),
            "PR is behind its base — not merged",
            id="behind",
        ),
        pytest.param(
            _set(pr={**PR_DATA, "head_sha": "f" * 40}),
            "PR changed — not merged",
            id="looked-up-head-differs",
        ),
        pytest.param(_set(pr=None), "PR changed — not merged", id="no-single-pr"),
    ],
)
@pytest.mark.parametrize("status_id", ["pr_created", "merge_failed"])
def test_run_not_merged_writes_nothing(
    fake: _FakeMerge,
    status_id: str,
    script: Callable[[_FakeMerge], None],
    message: str,
) -> None:
    script(fake)
    row = _row(status_id)
    result = MERGE.run(_ctx(row), row)
    assert result.ok is False
    assert result.message == message
    assert result.refresh == {"pr_health": False}
    assert not fake.finish_calls
    assert not fake.cache_calls
    assert not result.issues
    assert not result.memory


def test_pr_changed_message_names_the_change(fake: _FakeMerge) -> None:
    fake.check = MergeCheck("pr_changed")
    row = _row()
    assert "PR changed" in MERGE.run(_ctx(row), row).message


def _finish_fields(fake: _FakeMerge) -> dict[str, str | None]:
    """Return the comment fields of the outcome given to finish_merge_outcome."""
    outcome = fake.finish_calls[0][0][1]
    assert outcome.label_id == "merge_failed"
    assert outcome.reason == "merge_failed"
    return dict(outcome.comment_fields)


def test_run_405_clean_fields_name_branch_pr_and_state(fake: _FakeMerge) -> None:
    fake.attempt = REFUSED
    fake.state = "clean"
    row = _row()
    MERGE.run(_ctx(row), row)
    assert fake.poll_calls == [(REPO_URL, "1-x")]
    fields = _finish_fields(fake)
    assert fields["Stage"] == "Auto-merge"
    assert fields["Branch"] == f"1-x @ {SHA[:7]}"
    assert fields["PR"] == "#7"
    assert fields["Mergeable state"] == "clean"
    assert fields["HTTP status"] == "405"


def test_run_401_from_lookup_writes_merge_failed_without_pr(
    fake: _FakeMerge,
) -> None:
    fake.pr = GithubException(401, {"message": "nope"}, None)
    row = _row()
    assert MERGE.run(_ctx(row), row).message.startswith("merge failed: ")
    assert "PR" not in _finish_fields(fake)


def test_run_passes_repo_flags_and_skips_cache_when_no_label_written(
    fake: _FakeMerge,
) -> None:
    ref = dataclasses.replace(
        make_repo_ref("repo"), update_issue_labels=False, post_issue_comments=False
    )
    fake.finish_result = (0, False)
    row = _row()
    result = MERGE.run(_ctx(row, registry=RepoRegistry(refs=(ref,))), row)
    assert result.ok is True
    kwargs = fake.finish_calls[0][1]
    assert kwargs["update_issue_labels"] is False
    assert kwargs["post_issue_comments"] is False
    assert not fake.cache_calls
    assert not result.issues
    assert not result.memory
    assert result.refresh == {"pr_health": False}


def test_run_merged_but_label_write_failed_is_reported(fake: _FakeMerge) -> None:
    fake.finish_result = (1, False)
    row = _row()
    result = MERGE.run(_ctx(row), row)
    assert result.ok is False
    assert result.message == "merged PR #7 — label update failed"
    assert fake.finish_calls[0][1]["update_issue_labels"] is True
    assert not fake.cache_calls
    assert not result.issues
    assert not result.memory
    assert result.refresh == {"pr_health": False}


def test_run_error_is_not_ok(fake: _FakeMerge) -> None:
    fake.attempt = RuntimeError("boom")
    row = _row()
    result = MERGE.run(_ctx(row), row)
    assert result.ok is False
    assert result.message.startswith("merge error:")
    assert "boom" in result.message
    assert result.refresh == {"pr_health": False}
    assert not fake.finish_calls
    assert not fake.cache_calls


# ------------------------------------------------------------ post-merge force


def _scope_ctx(
    row: RowView, *, registry: RepoRegistry | None = None
) -> tuple[ActionContext, frozenset[tuple[str, int]]]:
    """Return a context scoping ``row`` and its neighbours, and the forced keys."""
    same_pr = _row(key=K2)
    same_pr_casefold = _row(key=("Owner/Repo", 3))
    no_pr = _row(key=("owner/repo", 4), pr=None)
    pr_without_number = _row(key=("owner/repo", 5), pr=_pr(number=None))
    other_repo = _row(key=("other/repo", 6))
    pr_row = _row(key=("owner/repo", 8), kind="pr")
    context_row = _row(key=("owner/repo", 9), context=True, selected_by=("parent",))
    rows = [
        row,
        same_pr,
        same_pr_casefold,
        no_pr,
        pr_without_number,
        other_repo,
        pr_row,
        context_row,
    ]
    ctx = ActionContext(
        options=HubOptions(),
        settings=Settings({}),
        registry=registry or make_registry("repo"),
        snapshot=make_snapshot(
            rows=rows, issues={KEY: make_issue(1, labels=["bug", PR_CREATED])}
        ),
        repo=None,
    )
    return ctx, frozenset({KEY, K2, ("Owner/Repo", 3)})


def test_run_merged_forces_pr_health_for_the_repos_active_prs(
    fake: _FakeMerge,
) -> None:
    row = _row()
    ctx, expected = _scope_ctx(row)
    result = MERGE.run(ctx, row)
    assert result.ok is True
    assert result.issues
    assert dict(result.force) == {"pr_health": expected}
    assert result.refresh == {"pr_health": False}
    assert fake.cache_calls


def test_run_merged_but_label_write_failed_still_forces(fake: _FakeMerge) -> None:
    fake.finish_result = (1, False)
    row = _row()
    ctx, expected = _scope_ctx(row)
    result = MERGE.run(ctx, row)
    assert result.ok is False
    assert result.message == "merged PR #7 — label update failed"
    assert dict(result.force) == {"pr_health": expected}


def test_run_merged_with_labels_off_still_forces(fake: _FakeMerge) -> None:
    ref = dataclasses.replace(make_repo_ref("repo"), update_issue_labels=False)
    fake.finish_result = (0, False)
    row = _row()
    ctx, expected = _scope_ctx(row, registry=RepoRegistry(refs=(ref,)))
    result = MERGE.run(ctx, row)
    assert result.ok is True
    assert not result.issues
    assert dict(result.force) == {"pr_health": expected}


@pytest.mark.usefixtures("fake")
def test_run_merged_without_other_rows_forces_the_merged_row() -> None:
    row = _row()
    result = MERGE.run(_ctx(row), row)
    assert dict(result.force) == {"pr_health": frozenset({KEY})}


@pytest.mark.parametrize(
    "script",
    [
        pytest.param(_set(attempt=REFUSED, state="dirty"), id="dirty"),
        pytest.param(_set(attempt=REFUSED, state="clean"), id="merge-failed"),
        pytest.param(_set(attempt=RuntimeError("boom")), id="exception"),
    ],
)
def test_run_not_merged_forces_nothing(
    fake: _FakeMerge, script: Callable[[_FakeMerge], None]
) -> None:
    script(fake)
    row = _row()
    ctx, _ = _scope_ctx(row)
    result = MERGE.run(ctx, row)
    assert result.ok is False
    assert not result.force
    assert result.refresh == {"pr_health": False}


@pytest.mark.usefixtures("fake")
def test_run_logs_one_line_per_merge(caplog: pytest.LogCaptureFixture) -> None:
    row = _row()
    with caplog.at_level(logging.INFO, logger=merge_action.__name__):
        MERGE.run(_ctx(row), row)
    records = [r for r in caplog.records if r.name == merge_action.__name__]
    assert len(records) == 1
    text = records[0].getMessage()
    assert text == f"Hub merge: issue #1 PR #7 at {SHA} → merged (None)"


# --------------------------------------------------------------------- pool


class _Blocking:
    """Merge run that records its thread name and waits for ``release``."""

    def __init__(self) -> None:
        self.release = threading.Event()
        self.started = threading.Event()
        self.thread = ""

    def __call__(self, ctx: ActionContext, row: RowView | None) -> ActionResult:
        """Record the thread, wait, succeed."""
        del ctx, row
        self.thread = threading.current_thread().name
        self.started.set()
        self.release.wait(10)
        return ActionResult(ok=True)


@pytest.fixture(name="blocking")
def fixture_blocking() -> Iterator[_Blocking]:
    """A ``_Blocking`` run, released at teardown."""
    block = _Blocking()
    yield block
    block.release.set()


def test_blocked_merge_does_not_block_a_normal_row_action(
    engine_factory: EngineFactory, blocking: _Blocking
) -> None:
    normal = Action(
        id="normal",
        label="normal",
        order=1,
        scope="row",
        applies=lambda *_: True,
        run=lambda _c, _r: ActionResult(ok=True),
    )
    recorder = SnapshotRecorder()
    src = FakeSource(result=SourceResult(issues=issue_facts(1, 2)))
    engine = engine_factory(
        sources=[src],
        actions=[dataclasses.replace(MERGE, run=blocking), normal],
        on_snapshot=recorder,
    )
    engine.start()

    def ready(snapshot: HubSnapshot) -> bool:
        state = snapshot.sources.get("src")
        return len(snapshot.rows) == 2 and state is not None and not state.running

    recorder.wait(ready)
    engine.set_view_mode(engine.snapshot.view_mode.id).result(5)

    merging = engine.run_action("merge", key=KEY)
    assert blocking.started.wait(5)
    assert engine.run_action("normal", key=K2).result(5).ok is True
    assert not merging.done()
    blocking.release.set()
    assert merging.result(5).ok is True
    wait_for(lambda: blocking.thread != "")
    assert blocking.thread.startswith("hub-action-long-")
