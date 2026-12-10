"""Shared hub test helpers: issues, catalogue, registry, rows, snapshots, fakes.

Self-contained: imports production code and sibling modules of ``tests/hub``
only, never other test packages.
Pytest applies the fixtures to every subfolder of ``tests/hub/``; test modules
import the plain helpers from ``tests.hub.conftest``.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from concurrent.futures import Future
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core import log_handlers
from mcp_coder.hub.core.assess.base import RowDraft
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.columns.base import ColumnSpec
from mcp_coder.hub.core.cycles import CYCLES, launch_bot
from mcp_coder.hub.core.cycles.base import CycleContext, Toggle
from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.filters import (
    COLUMN_FILTERS_KEY,
    Filters,
    filterable_columns,
    merge_column_filters,
)
from mcp_coder.hub.core.groups import FlatGrouper
from mcp_coder.hub.core.labels import LabelCatalogue, catalogue_from_config
from mcp_coder.hub.core.model import (
    AssessContext,
    Attention,
    CellKey,
    CellMap,
    Cost,
    Fact,
    GroupNode,
    HubSnapshot,
    IssueKey,
    LinkIndex,
    PartKey,
    RepoName,
    RepoRef,
    RowFacts,
    RowView,
    Scope,
    ViewMode,
)
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.render import render_row
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.results import ActionResult, CycleResult, SourceResult
from mcp_coder.hub.core.rows.base import RowSelector
from mcp_coder.hub.core.settings import Settings, SettingsStore
from mcp_coder.hub.core.sources.base import PollContext
from mcp_coder.hub.core.view_modes import VIEW_MODES
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.vscodeclaude.types import (
    Decision,
    DetectionSignals,
    IssueState,
    LivenessRule,
    LivenessVerdict,
    SessionAction,
    SessionAssessment,
    Transition,
    VSCodeClaudeSession,
)
from tests.hub.catalogue_config import CATALOGUE_CONFIG

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
DEFAULT_REPO = "owner/repo"

ACTIVE_MODE = ViewMode("active", "Active", 10, "active", "colours")


def make_issue(  # pylint: disable=too-many-arguments
    number: int,
    *,
    repo: str = DEFAULT_REPO,
    labels: Sequence[str] = (),
    state: str = "open",
    assignees: Sequence[str] = (),
    title: str | None = None,
    updated_at: str | None = "2026-01-01T00:00:00Z",
) -> IssueData:
    """Return a cached issue of ``repo`` (``owner/name``) with no open blocker.

    ``blocked_by_open`` is ``0``: a missing count reads as unknown, which the
    hold contributor reports as a why-line on every row.
    """
    return {
        "number": number,
        "title": title if title is not None else f"Issue {number}",
        "body": "",
        "state": state,
        "labels": list(labels),
        "assignees": list(assignees),
        "user": None,
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": updated_at,
        "url": f"https://github.com/{repo}/issues/{number}",
        "locked": False,
        "author_association": None,
        "blocked_by_open": 0,
    }


def make_session(
    number: int, *, repo: str = DEFAULT_REPO, folder: str | None = None
) -> VSCodeClaudeSession:
    """Return a session of ``repo`` issue ``number``; folder ``C:/w/<name>_<n>``."""
    return {
        "folder": folder or f"C:/w/{repo.split('/')[-1]}_{number}",
        "repo": repo,
        "issue_number": number,
        "status": "status-07:code-review",
        "vscode_pid": None,
        "vscode_pid_create_time": None,
        "started_at": "2026-01-01T00:00:00Z",
        "is_intervention": False,
        "last_active": None,
        "last_active_rule": None,
    }


def make_assessment(
    folder: str,
    *,
    action: SessionAction = SessionAction.KEEP_ACTIVE,
    reason: str = "",
    is_open: bool = True,
) -> SessionAssessment:
    """Return an assessment of a live session in an existing folder."""
    return SessionAssessment(
        folder=folder,
        signals=DetectionSignals(
            folder_exists=True,
            title_match=True,
            cmdline_match=False,
            pid_alive=False,
            found_pid=None,
            age_seconds=0.0,
            within_grace=False,
            directory_empty=False,
            window_count=1,
            title_authoritative=True,
        ),
        verdict=LivenessVerdict(active=True, rule=LivenessRule.TITLE),
        issue_state=IssueState(
            is_open=is_open,
            is_stale=False,
            is_blocked=False,
            is_unassigned=False,
            is_eligible=True,
        ),
        transition=Transition(flipped_to_inactive=False, prior_last_active=True),
        decision=Decision(action=action, reason=reason, destructive=False),
        git_status="Clean",
    )


def make_catalogue() -> LabelCatalogue:
    """Return the fixture catalogue.

    Statuses 01 (default), 01b, 02, 03, 04 and 06f (failure); 01, 04 and 06f
    are session-eligible. Ignore labels ``Epic`` and ``Overview`` (epic) and
    ``wait``.
    """
    return catalogue_from_config(CATALOGUE_CONFIG)


def make_repo_ref(name: str, order: int = 0) -> RepoRef:
    """Return the ``RepoRef`` of section ``name``, full name ``owner/<name>``."""
    return RepoRef(
        name=RepoName(name),
        full_name=f"owner/{name}",
        repo_url=f"https://github.com/owner/{name}",
        executor_job_path=None,
        order=order,
        auto_merge=False,
        update_issue_labels=True,
        post_issue_comments=True,
    )


def make_registry(*names: str) -> RepoRegistry:
    """Return a registry with one repo per name, ``order`` = position."""
    return RepoRegistry(
        refs=tuple(make_repo_ref(name, i) for i, name in enumerate(names))
    )


def make_context(**overrides: Any) -> AssessContext:
    """Return an ``AssessContext`` with fixture defaults; keywords replace fields."""
    values: dict[str, Any] = {
        "labels": make_catalogue(),
        "repos": make_registry("repo"),
        "options": HubOptions(),
        "settings": Settings({}),
        "me": "me",
        "links": LinkIndex(),
        "status_rows": {},
        "memory": {},
        "global_facts": {},
        "now": NOW,
    }
    values.update(overrides)
    return AssessContext(**values)


def _repo_of(issue: IssueData) -> str:
    return issue["url"].removeprefix("https://github.com/").split("/issues/")[0]


def make_row_facts(
    issue: IssueData,
    *,
    repo: RepoRef | None = None,
    parts: Mapping[str, Fact[Any]] | None = None,
) -> RowFacts:
    """Return the row facts of ``issue``; the repo defaults to the issue URL's."""
    if repo is None:
        repo = make_repo_ref(_repo_of(issue).split("/")[1])
    return RowFacts(
        key=(repo.full_name, issue["number"]),
        repo=repo,
        issue=Fact(issue, NOW),
        _parts=dict(parts or {}),
    )


def make_row(**overrides: Any) -> RowView:
    """Return a rendered non-context row of issue 1; keywords replace fields.

    ``columns`` (default ``COLUMNS``) are the columns rendered into ``render``.
    """
    columns: Sequence[ColumnSpec] = overrides.pop("columns", COLUMNS)
    values: dict[str, Any] = {
        "key": (DEFAULT_REPO, 1),
        "repo_name": RepoName("repo"),
        "title": "Issue 1",
        "url": f"https://github.com/{DEFAULT_REPO}/issues/1",
        "selected_by": ("active",),
        "context": False,
        "status": None,
        "category": None,
        "assignment": "none",
        "attention": Attention.NONE,
        "attention_reasons": (),
        "held": False,
        "hold_reasons": (),
        "next_action": "",
        "why": (),
        "inline_action": None,
        "cells": CellMap(),
        "priority": (0, "", 0, 1),
        "stale": frozenset(),
        "next_to_pick": False,
        "dimmed": False,
        "busy": None,
    }
    values.update(overrides)
    return render_row(RowView(**values), columns)


def make_snapshot(
    *,
    rows: Sequence[RowView] = (),
    issues: Mapping[IssueKey, IssueData] | None = None,
    **overrides: Any,
) -> HubSnapshot:
    """Return a snapshot listing ``rows``; issues default to one per row."""
    if issues is None:
        issues = {
            row.key: make_issue(row.key[1], repo=row.key[0], title=row.title)
            for row in rows
        }
    values: dict[str, Any] = {
        "issues": issues,
        "global_facts": {},
        "links": LinkIndex(),
        "view_mode": ACTIVE_MODE,
        "scope_rows": tuple(rows),
        "rows": tuple(rows),
        "groups": tuple(
            GroupNode(key=row.key, label=row.title, row=row, children=[], summary=None)
            for row in rows
        ),
        "footer": (),
        "repos": {},
        "sources": {},
        "cycles": {},
        "taken_at": NOW,
    }
    values.update(overrides)
    return HubSnapshot(**values)


class FakeActionRunner:
    """Records action calls and returns resolved futures of scripted results."""

    def __init__(self, results: Mapping[str, ActionResult] | None = None) -> None:
        self.results = dict(results or {})
        self.calls: list[tuple[str, IssueKey | None, RepoName | None]] = []

    def run(
        self,
        action_id: str,
        key: IssueKey | None = None,
        repo: RepoName | None = None,
    ) -> Future[ActionResult]:
        """Record the call; resolve to the scripted result (unknown id: not ok)."""
        self.calls.append((action_id, key, repo))
        future: Future[ActionResult] = Future()
        future.set_result(
            self.results.get(
                action_id, ActionResult(ok=False, message=f"unknown {action_id}")
            )
        )
        return future


def _resolved_none() -> Future[None]:
    future: Future[None] = Future()
    future.set_result(None)
    return future


class FakeEngine:  # pylint: disable=too-many-instance-attributes
    """Front-end stand-in for ``HubEngine``: emits scripted snapshots in order.

    ``settings_path`` is required so a fake never touches the user's
    ``hub.json``. Setters write through the store like the real engine, record
    the call and return a resolved future.
    """

    def __init__(
        self,
        snapshots: Sequence[HubSnapshot] = (),
        runner: FakeActionRunner | None = None,
        *,
        settings_path: Path,
        columns: Sequence[ColumnSpec] | None = None,
    ) -> None:
        self._pending = list(snapshots)
        self.runner = runner if runner is not None else FakeActionRunner()
        self.snapshot: HubSnapshot = make_snapshot()
        self.on_snapshot: Callable[[HubSnapshot], None] | None = None
        self.settings = SettingsStore(settings_path)
        self.columns: tuple[ColumnSpec, ...] = tuple(
            columns if columns is not None else COLUMNS
        )
        self.log_handlers: dict[str, logging.Handler] = {}
        self.started = False
        self.stopped = False
        self.view_modes_set: list[str] = []
        self.filters_set: list[Filters] = []
        self.column_filters_set: list[dict[str, list[str]]] = []

    def start(self) -> None:
        """Record the start."""
        self.started = True

    def stop(self) -> None:
        """Record the stop."""
        self.stopped = True

    def set_filters(self, filters: Filters) -> Future[None]:
        """Save the filters to the store and record them."""
        self.settings.update("filters", lambda _old: filters.to_dict(), notify=False)
        self.filters_set.append(filters)
        return _resolved_none()

    def set_view_mode(self, mode_id: str) -> Future[None]:
        """Save the view mode to the store and record it."""
        self.settings.update("view_mode", lambda _old: mode_id, notify=False)
        self.view_modes_set.append(mode_id)
        return _resolved_none()

    def set_column_filters(self, mapping: Mapping[str, Sequence[str]]) -> Future[None]:
        """Save the column filters to the store and record them."""
        ids = frozenset(filterable_columns(self.columns))
        self.settings.update(
            COLUMN_FILTERS_KEY,
            lambda old: merge_column_filters(old, mapping, ids),
            notify=False,
        )
        self.column_filters_set.append({k: list(v) for k, v in mapping.items()})
        return _resolved_none()

    def emit_next(self) -> HubSnapshot:
        """Publish the next scripted snapshot to ``on_snapshot`` and return it."""
        self.snapshot = self._pending.pop(0)
        if self.on_snapshot is not None:
            self.on_snapshot(self.snapshot)
        return self.snapshot

    def run_action(
        self,
        action_id: str,
        key: IssueKey | None = None,
        repo: RepoName | None = None,
    ) -> Future[ActionResult]:
        """Delegate to the ``FakeActionRunner``."""
        return self.runner.run(action_id, key, repo)


def issue_facts(
    *numbers: int, repo: str = DEFAULT_REPO, at: datetime | None = NOW
) -> dict[IssueKey, Fact[IssueData]]:
    """Return issue facts of ``repo`` keyed ``(repo, number)``, read at ``at``."""
    return {(repo, n): Fact(make_issue(n, repo=repo), at) for n in numbers}


def select_all(
    name: str = "active", order: int = 10, scopes: Sequence[Scope] = ("active", "all")
) -> RowSelector:
    """Return a row selector picking every cached issue."""
    return RowSelector(name, order, frozenset(scopes), lambda issues, *_: set(issues))


@dataclass(frozen=True)
class FnContributor:
    """Row contributor whose rule is a plain function."""

    name: str
    order: int
    fn: Callable[[RowFacts, AssessContext, RowDraft], None]

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Apply ``fn``."""
        self.fn(facts, ctx, draft)


PART_CELL: CellKey[tuple[Any, str | None] | None] = CellKey("part")


def part_cell(part: str) -> FnContributor:
    """Return a contributor copying ``(value, error)`` of the row part into a cell."""

    def fn(facts: RowFacts, _ctx: AssessContext, draft: RowDraft) -> None:
        fact = facts.get(PartKey[Any](part))
        draft.set_cell(PART_CELL, (fact.value, fact.error) if fact else None)

    return FnContributor(f"part-{part}", 500, fn)


def wait_for(predicate: Callable[[], bool], timeout: float = 5.0) -> None:
    """Poll ``predicate`` until it holds; fail the test after ``timeout`` seconds."""
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() >= deadline:
            raise AssertionError(f"Condition not met within {timeout} s")
        time.sleep(0.005)


class FakeClock:
    """Engine clock the test moves by hand."""

    def __init__(self, start: datetime = NOW) -> None:
        self._lock = threading.Lock()
        self._now = start

    def __call__(self) -> datetime:
        """Return the current fake time."""
        with self._lock:
            return self._now

    def advance(self, delta: timedelta) -> datetime:
        """Move the clock forward and return the new time."""
        with self._lock:
            self._now += delta
            return self._now


class FakeSource:  # pylint: disable=too-many-instance-attributes
    """Fact source returning ``result`` (raising it when it is an exception).

    ``gate`` blocks each poll until set (set by default); ``contexts`` records
    every poll's context in start order.
    """

    def __init__(  # pylint: disable=too-many-arguments
        self,
        name: str = "src",
        *,
        result: SourceResult | Exception | None = None,
        cost: Cost = "local",
        interval: timedelta = timedelta(minutes=1),
        after: Sequence[str] = (),
        enabled: bool = True,
    ) -> None:
        self.name = name
        self.cost: Cost = cost
        self.interval = interval
        self.after = tuple(after)
        self.is_enabled = enabled
        self.result: SourceResult | Exception = (
            result if result is not None else SourceResult()
        )
        self.contexts: list[PollContext] = []
        self.gate = threading.Event()
        self.gate.set()
        self._lock = threading.Lock()

    def enabled(self, settings: Settings) -> bool:
        """Return ``is_enabled``."""
        del settings
        return self.is_enabled

    def poll(self, ctx: PollContext) -> SourceResult:
        """Record the context, wait for the gate, return or raise ``result``."""
        with self._lock:
            self.contexts.append(ctx)
        self.gate.wait(5)
        outcome = self.result
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    @property
    def polls(self) -> int:
        """Number of polls started."""
        with self._lock:
            return len(self.contexts)


class FakeCycle:  # pylint: disable=too-many-instance-attributes
    """Cycle returning its scripted results in order (``CycleResult()`` after).

    A run waits until ``gate`` or the run's stop event is set (``gate`` is set
    by default) and records in ``stopped`` whether it was stopped.
    """

    def __init__(
        self,
        name: str = "cyc",
        *,
        toggle: Toggle = "interactive",
        interval: timedelta = timedelta(minutes=1),
        results: Sequence[CycleResult | Exception] = (),
    ) -> None:
        self.name = name
        self.cost: Cost = "local"
        self.interval = interval
        self.toggle: Toggle = toggle
        self.results = list(results)
        self.contexts: list[CycleContext] = []
        self.stopped: list[bool] = []
        self.running = 0
        self.max_running = 0
        self.gate = threading.Event()
        self.gate.set()
        self._lock = threading.Lock()

    def run(self, ctx: CycleContext) -> CycleResult:
        """Record the context, wait for gate or stop, return the next result."""
        with self._lock:
            self.contexts.append(ctx)
            self.running += 1
            self.max_running = max(self.max_running, self.running)
        try:
            deadline = time.monotonic() + 5
            while not (self.gate.is_set() or ctx.stop.is_set()):
                if time.monotonic() >= deadline:
                    break
                self.gate.wait(0.005)
            with self._lock:
                self.stopped.append(ctx.stop.is_set())
                outcome = self.results.pop(0) if self.results else CycleResult()
            if isinstance(outcome, Exception):
                raise outcome
            return outcome
        finally:
            with self._lock:
                self.running -= 1


class FakeTriggeredCycle(FakeCycle):
    """``FakeCycle`` with a ``signature``: returns ``sig`` (raising it when it is an exception).

    ``signature_repos`` records the ``repos`` of every ``signature`` call.
    """

    def __init__(self, name: str = "cyc", **kwargs: Any) -> None:
        super().__init__(name, **kwargs)
        self.sig: object = "initial"
        self.signature_repos: list[tuple[RepoName, ...]] = []

    def signature(
        self,
        snapshot: HubSnapshot,
        repos: tuple[RepoName, ...],
        registry: RepoRegistry,
    ) -> object:
        """Record ``repos``; return or raise ``sig``."""
        del snapshot, registry
        with self._lock:
            self.signature_repos.append(repos)
            sig = self.sig
        if isinstance(sig, Exception):
            raise sig
        return sig

    @property
    def signature_calls(self) -> int:
        """Number of ``signature`` calls."""
        with self._lock:
            return len(self.signature_repos)


class SnapshotRecorder:
    """``on_snapshot`` callback recording every snapshot and its thread name."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.snapshots: list[HubSnapshot] = []
        self.threads: list[str] = []

    def __call__(self, snapshot: HubSnapshot) -> None:
        """Record the snapshot."""
        with self._lock:
            self.snapshots.append(snapshot)
            self.threads.append(threading.current_thread().name)

    @property
    def last(self) -> HubSnapshot | None:
        """The last recorded snapshot."""
        with self._lock:
            return self.snapshots[-1] if self.snapshots else None

    def wait(
        self, predicate: Callable[[HubSnapshot], bool], timeout: float = 5.0
    ) -> HubSnapshot:
        """Wait for a recorded snapshot matching ``predicate`` and return it."""
        found: list[HubSnapshot] = []

        def check() -> bool:
            last = self.last
            if last is not None and predicate(last):
                found.append(last)
                return True
            return False

        wait_for(check, timeout)
        return found[0]


class EngineFactory:
    """Builds ``HubEngine``s with fixture defaults; stops them at teardown."""

    def __init__(self, tmp_path: Path) -> None:
        self._tmp_path = tmp_path
        self.engines: list[HubEngine] = []

    def __call__(
        self,
        *,
        settings: Mapping[str, Any] | None = None,
        repos: RepoRegistry | None = None,
        **overrides: Any,
    ) -> HubEngine:
        """Return an engine; ``settings`` is written to its ``hub.json`` first.

        Defaults: no sources / cycles / actions, one selector picking every
        cached issue, a registry provider returning ``repos`` (default
        ``owner/repo``), a ``FakeClock``, a ``SnapshotRecorder`` and a one-hour
        tick (tests call ``tick()``). Keywords replace ``HubEngine`` arguments.
        """
        path = self._tmp_path / f"hub{len(self.engines)}.json"
        if settings is not None:
            path.write_text(json.dumps(settings), encoding="utf-8")
        if repos is None:
            repos = make_registry("repo")
        values: dict[str, Any] = {
            "options": HubOptions(),
            "sources": [],
            "cycles": [],
            "selectors": [select_all()],
            "contributors": [],
            "view_modes": VIEW_MODES,
            "columns": [],
            "link_builders": [],
            "grouper": FlatGrouper(),
            "actions": [],
            "segments": [],
            "settings": SettingsStore(path),
            "on_snapshot": SnapshotRecorder(),
            "clock": FakeClock(),
            "registry": lambda: (repos, None),
            "tick_seconds": 3600.0,
            "stop_timeout": 0.5,
        }
        values.update(overrides)
        engine = HubEngine(**values)
        self.engines.append(engine)
        return engine

    def stop_all(self) -> None:
        """Stop every engine built."""
        for engine in self.engines:
            engine.stop()


@pytest.fixture(autouse=True)
def _redirect_hub_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Point ``hub.log`` at ``tmp_path`` so no test writes the user's log."""
    monkeypatch.setattr(
        log_handlers, "hub_log_path", lambda: tmp_path / "logs" / "hub.log"
    )


@pytest.fixture(name="bot_wiring", autouse=True)
def fixture_bot_wiring(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[Any]]:
    """Swap each registered bot cycle's dispatch and client factory for failing recorders.

    Yields the original ``(dispatch, client_factory)`` pairs, in ``CYCLES`` order.
    """
    calls: list[tuple[Any, ...]] = []

    def record(*args: Any, **_kwargs: Any) -> Any:
        calls.append(args)
        raise AssertionError("real run_dispatch_cycle reached in tests/hub")

    bots = [c for c in CYCLES if isinstance(c, launch_bot.LaunchBotCycle)]
    # pylint: disable-next=protected-access
    originals = [(bot._dispatch, bot._client_factory) for bot in bots]
    for bot in bots:
        monkeypatch.setattr(bot, "_dispatch", record)
        monkeypatch.setattr(bot, "_client_factory", record)
    yield originals
    assert not calls, "real run_dispatch_cycle reached in tests/hub"


@pytest.fixture(name="engine_factory")
def fixture_engine_factory(tmp_path: Path) -> Iterator[EngineFactory]:
    """An ``EngineFactory``; its engines are stopped at teardown."""
    factory = EngineFactory(tmp_path)
    yield factory
    factory.stop_all()


@pytest.fixture(name="catalogue")
def fixture_catalogue() -> LabelCatalogue:
    """The fixture label catalogue."""
    return make_catalogue()


@pytest.fixture(name="registry")
def fixture_registry() -> RepoRegistry:
    """A registry with the one repo ``owner/repo``."""
    return make_registry("repo")


@pytest.fixture(name="snapshot_builder")
def fixture_snapshot_builder() -> Callable[..., HubSnapshot]:
    """The ``make_snapshot`` builder."""
    return make_snapshot


@pytest.fixture(name="fake_engine")
def fixture_fake_engine(tmp_path: Path) -> FakeEngine:
    """A ``FakeEngine`` without scripted snapshots, its store under ``tmp_path``."""
    return FakeEngine(settings_path=tmp_path / "fake_hub.json")
