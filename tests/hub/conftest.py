"""Shared hub test helpers: issues, catalogue, registry, rows, snapshots, fakes.

Self-contained: imports production code and sibling modules of ``tests/hub``
only, never other test packages.
Pytest applies the fixtures to every subfolder of ``tests/hub/``; test modules
import the plain helpers from ``tests.hub.conftest`` (session helpers from
``tests.hub.session_fixtures``).
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from concurrent.futures import Future
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core import log_handlers
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.columns.base import ColumnSpec
from mcp_coder.hub.core.cycles import CYCLES, launch_bot
from mcp_coder.hub.core.cycles.base import CycleContext, Toggle
from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.engine_futures import resolved
from mcp_coder.hub.core.favourite_entries import LOCAL_FAVOURITES_KEY
from mcp_coder.hub.core.filters import (
    COLUMN_FILTERS_KEY,
    Filters,
    filterable_columns,
    merge_column_filters,
)
from mcp_coder.hub.core.groups import FlatGrouper
from mcp_coder.hub.core.labels import LabelCatalogue
from mcp_coder.hub.core.model import (
    Cost,
    HubSnapshot,
    IssueKey,
    RepoName,
)
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.results import (
    ActionResult,
    CycleResult,
    RefreshOutcome,
    SourceResult,
)
from mcp_coder.hub.core.rows.favourites import toggle_local_favourite
from mcp_coder.hub.core.settings import (
    SETTINGS_VERSION,
    SETTINGS_VERSION_KEY,
    Settings,
    SettingsStore,
)
from mcp_coder.hub.core.sources.base import PollContext
from mcp_coder.hub.core.view_modes import VIEW_MODES
from tests.hub.builders import (
    NOW,
    make_catalogue,
    make_registry,
    make_snapshot,
    select_all,
)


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
        self.local_favourites_set: list[tuple[IssueKey, bool]] = []
        self.refreshes: list[tuple[str | None, bool]] = []
        self.refresh_future: Future[RefreshOutcome] = resolved(RefreshOutcome.DONE)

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

    def set_local_favourite(self, key: IssueKey, on: bool) -> Future[None]:
        """Save the local favourite to the store, record it, emit a pending snapshot.

        A pending scripted snapshot reaches ``on_snapshot`` before the future is
        returned, as the real engine publishes before its future resolves;
        with none pending nothing is emitted.
        """
        self.settings.update(
            LOCAL_FAVOURITES_KEY,
            lambda old: toggle_local_favourite(old, key, on),
            notify=False,
        )
        self.local_favourites_set.append((key, on))
        if self._pending:
            self.emit_next()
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

    def refresh(
        self, source: str | None = None, full: bool = False
    ) -> Future[RefreshOutcome]:
        """Record the call; return ``refresh_future``."""
        self.refreshes.append((source, full))
        return self.refresh_future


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
        marker: bool = True,
        **overrides: Any,
    ) -> HubEngine:
        """Return an engine; ``settings`` is written to its ``hub.json`` first.

        With ``marker`` (default) the file gets the settings version, so it is
        not migrated; ``marker=False`` gives a pre-migration ``hub.json``.
        Defaults: no sources / cycles / actions, one selector picking every
        cached issue, a registry provider returning ``repos`` (default
        ``owner/repo``), a ``FakeClock``, a ``SnapshotRecorder`` and a one-hour
        tick (tests call ``tick()``). Keywords replace ``HubEngine`` arguments.
        """
        path = self._tmp_path / f"hub{len(self.engines)}.json"
        if settings is not None:
            saved = {SETTINGS_VERSION_KEY: SETTINGS_VERSION} if marker else {}
            path.write_text(json.dumps({**saved, **settings}), encoding="utf-8")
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
    """Point ``hub.log`` and ``hub-launch.log`` at ``tmp_path``, not the user's."""
    paths = {"hub_log_path": "hub.log", "hub_launch_log_path": "hub-launch.log"}
    for attr, name in paths.items():
        monkeypatch.setattr(log_handlers, attr, lambda p=tmp_path / "logs" / name: p)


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
