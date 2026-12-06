"""Hub engine: schedules sources and cycles, runs actions and publishes snapshots.

Threads: one scheduler loop calls ``tick()``; sources (4 workers), actions
(2 workers) and one worker per cycle do the work; one publish worker merges
every result and runs every publish, so callers never block.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Sequence
from concurrent.futures import Future
from datetime import UTC, datetime
from typing import Any, TypeVar

from .actions.base import Action, ActionContext
from .assess.base import RowContributor
from .columns.base import ColumnSpec
from .cycles.base import Cycle, CycleContext, cycle_repos
from .engine_cycles import CycleRunner
from .filters import Filters
from .footer.base import FooterSegment
from .groups import Grouper
from .links import LinkIndexBuilder
from .model import (
    HubSnapshot,
    IssueKey,
    RepoName,
    RowView,
    ViewMode,
    empty_snapshot,
)
from .options import HubOptions
from .publish import PublishInputs, Registries, build_snapshot
from .repos import RepoRegistry
from .results import ActionResult, CycleResult, RefreshOutcome, SourceResult
from .rows.base import RowSelector
from .scheduler import ItemState, due, next_due
from .settings import Settings, SettingsStore
from .sources.base import FactSource, PollContext
from .sources.issue_cache import SOURCE_NAME as ISSUE_CACHE
from .state import EngineState
from .view_modes import resolve_view_mode
from .workers import DaemonWorkers

logger = logging.getLogger(__name__)

T = TypeVar("T")

RegistryProvider = Callable[[], tuple[RepoRegistry, str | None]]


def _utc_now() -> datetime:
    return datetime.now(UTC)


def empty_registry() -> tuple[RepoRegistry, str | None]:
    """Registry provider without repos and without a config error.

    Returns:
        An empty ``RepoRegistry`` and ``None``.
    """
    return RepoRegistry(), None


def _resolved(value: T) -> Future[T]:
    future: Future[T] = Future()
    future.set_result(value)
    return future


def _combine(subs: Sequence[Future[RefreshOutcome]]) -> Future[RefreshOutcome]:
    """Return a future resolving once every sub-future resolved.

    Returns:
        ``ERROR`` if any sub-future ended in ``ERROR``, else ``DONE``.
    """
    combined: Future[RefreshOutcome] = Future()
    if not subs:
        combined.set_result(RefreshOutcome.DONE)
        return combined
    lock = threading.Lock()
    remaining = [len(subs)]

    def on_done(_sub: Future[RefreshOutcome]) -> None:
        with lock:
            remaining[0] -= 1
            if remaining[0]:
                return
        outcomes = [sub.result() for sub in subs]
        failed = RefreshOutcome.ERROR in outcomes
        combined.set_result(RefreshOutcome.ERROR if failed else RefreshOutcome.DONE)

    for sub in subs:
        sub.add_done_callback(on_done)
    return combined


class HubEngine:  # pylint: disable=too-many-instance-attributes
    """Builds ``HubSnapshot``s from the registered sources, cycles and stages."""

    def __init__(  # pylint: disable=too-many-arguments,too-many-locals
        self,
        *,
        options: HubOptions,
        sources: Sequence[FactSource],
        cycles: Sequence[Cycle],
        selectors: Sequence[RowSelector],
        contributors: Sequence[RowContributor],
        view_modes: Sequence[ViewMode],
        columns: Sequence[ColumnSpec],
        link_builders: Sequence[LinkIndexBuilder],
        grouper: Grouper,
        actions: Sequence[Action],
        segments: Sequence[FooterSegment],
        settings: SettingsStore,
        on_snapshot: Callable[[HubSnapshot], None],
        clock: Callable[[], datetime] = _utc_now,
        registry: RegistryProvider = empty_registry,
        tick_seconds: float = 1.0,
        stop_timeout: float = 2.0,
    ) -> None:
        self._options = options
        self._sources = {source.name: source for source in sources}
        self._cycles = list(cycles)
        self._columns = tuple(columns)
        self._actions = {action.id: action for action in actions}
        self._registries = Registries(
            selectors=tuple(selectors),
            contributors=tuple(contributors),
            view_modes=tuple(view_modes),
            link_builders=tuple(link_builders),
            grouper=grouper,
            segments=tuple(segments),
        )
        self._store = settings
        self._on_snapshot = on_snapshot
        self._clock = clock
        self._registry_provider = registry
        self._tick_seconds = tick_seconds
        self._stop_timeout = stop_timeout

        self._state = EngineState(self._sources, (c.name for c in self._cycles))
        self._sched_lock = threading.Lock()
        self._tick_lock = threading.Lock()
        self._items = {name: ItemState() for name in self._sources}
        self._active_keys: frozenset[IssueKey] = frozenset()
        self._registry: tuple[RepoRegistry, str | None] = (RepoRegistry(), None)
        self._shown: set[RepoName] = set()
        mode = resolve_view_mode(view_modes, settings.get("view_mode"))
        self._snapshot = empty_snapshot(mode, clock())

        self._source_workers = DaemonWorkers("hub-source", 4)
        self._action_workers = DaemonWorkers("hub-action", 2)
        self._publish_workers = DaemonWorkers("hub-publish", 1)
        self._cycle_runner = CycleRunner(self._cycles, self._cycle_done)
        self._stopping = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def snapshot(self) -> HubSnapshot:
        """The last published snapshot."""
        return self._snapshot

    @property
    def settings(self) -> SettingsStore:
        """The engine's settings store; the one instance the front end uses."""
        return self._store

    @property
    def columns(self) -> tuple[ColumnSpec, ...]:
        """The registered columns, for the front end."""
        return self._columns

    # ------------------------------------------------------------------ life cycle

    def start(self) -> None:
        """Register the settings callback, run a first tick, start the loop."""
        self._store.set_on_change(self._on_settings_change)
        try:
            self.tick()
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("Hub scheduler tick failed")
        self._shown = self._shown_repos(self._registry[0], self._store.snapshot())
        self._publish_workers.submit(self._publish)
        self._thread = threading.Thread(
            target=self._loop, name="hub-scheduler", daemon=True
        )
        self._thread.start()

    def _loop(self) -> None:
        while not self._stopping.wait(self._tick_seconds):
            try:
                self.tick()
            except Exception:  # pylint: disable=broad-exception-caught
                logger.exception("Hub scheduler tick failed")

    def stop(self) -> None:
        """Stop the loop, join the cycles, then the other pools up to a timeout."""
        self._stopping.set()
        if self._thread is not None:
            self._thread.join()
        self._cycle_runner.stop_all()
        for workers in (
            self._source_workers,
            self._action_workers,
            self._publish_workers,
        ):
            workers.shutdown(self._stop_timeout)
        self._store.set_on_change(None)

    # ------------------------------------------------------------------ scheduling

    def tick(self) -> None:
        """Reload the registry and start every due source and cycle."""
        with self._tick_lock:
            now = self._clock()
            self._registry = self._registry_provider()
            settings = self._store.snapshot()
            intervals = {
                source.name: source.interval
                for source in self._sources.values()
                if source.enabled(settings)
            }
            with self._sched_lock:
                names = due(self._items, intervals, now)
            for name in names:
                self._start_source(name, full=False, waiters=[])
            self._cycle_runner.start_due(
                now,
                {cycle.name: cycle.interval for cycle in self._cycles},
                self._make_cycle_ctx,
            )
            with self._sched_lock:
                dues = {
                    name: next_due(item, intervals.get(name), now)
                    for name, item in self._items.items()
                }
            for name, when in dues.items():
                self._state.update_source(name, next_due=when)

    def refresh(
        self, source: str | None = None, full: bool = False
    ) -> Future[RefreshOutcome]:
        """Poll one source (or every enabled one) now.

        A running source queues one re-run that gets ``full`` too.

        Returns:
            A future resolving to ``ERROR`` if any poll failed, else ``DONE``;
            an unknown source name resolves to ``ERROR`` at once.
        """
        if source is not None and source not in self._sources:
            return _resolved(RefreshOutcome.ERROR)
        if source is not None:
            names = [source]
        else:
            settings = self._store.snapshot()
            names = [s.name for s in self._sources.values() if s.enabled(settings)]
        subs: list[Future[RefreshOutcome]] = []
        for name in names:
            sub: Future[RefreshOutcome] = Future()
            subs.append(sub)
            self._start_source(name, full=full, waiters=[sub])
        return _combine(subs)

    def _start_source(
        self, name: str, *, full: bool, waiters: list[Future[RefreshOutcome]]
    ) -> None:
        """Start the source, or queue one re-run when it is running."""
        now = self._clock()
        with self._sched_lock:
            item = self._items[name]
            if item.running:
                item.rerun = True
                item.rerun_full = item.rerun_full or full
                item.next_waiters.extend(waiters)
                return
            item.running = True
            item.last_started = now
            item.waiters = list(waiters)
            active_keys = self._active_keys
        self._state.update_source(name, running=True, last_started=now)
        ctx = PollContext(
            repos=self._registry[0],
            settings=self._store.snapshot(),
            snapshot=self._snapshot,
            active_keys=active_keys,
            full=full,
        )
        self._source_workers.submit(self._run_source, name, ctx)

    def _run_source(self, name: str, ctx: PollContext) -> None:
        """Poll on a source worker; hand the outcome to the publish worker."""
        result: SourceResult | None = None
        error: BaseException | None = None
        try:
            result = self._sources[name].poll(ctx)
        except Exception as exc:  # pylint: disable=broad-exception-caught
            error = exc
        self._publish_workers.submit(self._finish_source, name, result, error)

    def _finish_source(
        self, name: str, result: SourceResult | None, error: BaseException | None
    ) -> None:
        """Merge (or mark the failure), reset the bookkeeping, publish, resolve."""
        outcome = RefreshOutcome.ERROR
        try:
            now = self._clock()
            if result is None:
                message = str(error)
                logger.warning("Hub source %s failed: %s", name, message)
                self._state.mark_error(name, message)
                self._state.update_source(name, last_error=message)
            else:
                self._state.merge(
                    name, result, registry=self._registry[0], replace_globals=False
                )
                self._state.update_source(name, last_ok=now, last_error=None)
                outcome = RefreshOutcome.DONE
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("Hub source %s: merge failed", name)
            outcome = RefreshOutcome.ERROR
        finally:
            waiters, rerun = self._release_source(name)
        self._publish()
        for waiter in waiters:
            if not waiter.done():
                waiter.set_result(outcome)
        if rerun is not None:
            self._start_source(name, full=rerun[0], waiters=rerun[1])
        if outcome is RefreshOutcome.DONE:
            self._trigger_followers(name)

    def _release_source(
        self, name: str
    ) -> tuple[
        list[Future[RefreshOutcome]],
        tuple[bool, list[Future[RefreshOutcome]]] | None,
    ]:
        """Mark the source not running.

        Returns:
            The waiters of the ended run, and ``(full, waiters)`` of the queued
            re-run (``None`` when none is queued).
        """
        rerun: tuple[bool, list[Future[RefreshOutcome]]] | None = None
        with self._sched_lock:
            item = self._items[name]
            item.running = False
            waiters, item.waiters = item.waiters, []
            if item.rerun:
                rerun = (item.rerun_full, item.next_waiters)
                item.rerun, item.rerun_full, item.next_waiters = False, False, []
        self._state.update_source(name, running=False)
        return waiters, rerun

    def _trigger_followers(self, name: str) -> None:
        settings = self._store.snapshot()
        for follower in self._sources.values():
            if name in follower.after and follower.enabled(settings):
                self._start_source(follower.name, full=False, waiters=[])

    # ------------------------------------------------------------------ cycles

    def _make_cycle_ctx(
        self, cycle: Cycle, stop: threading.Event
    ) -> CycleContext | None:
        registry = self._registry[0]
        settings = self._store.snapshot()
        repos = cycle_repos(cycle.toggle, registry, settings, self._options)
        if not repos:
            return None
        self._state.update_cycle(cycle.name, running=True)
        return CycleContext(
            repos=repos,
            registry=registry,
            options=self._options,
            settings=settings,
            snapshot=self._snapshot,
            stop=stop,
        )

    def _cycle_done(
        self,
        cycle: Cycle,
        result: CycleResult | None,
        error: BaseException | None,
    ) -> None:
        """Hand a finished cycle run to the publish worker."""
        self._publish_workers.submit(self._finish_cycle, cycle, result, error)

    def _finish_cycle(
        self,
        cycle: Cycle,
        result: CycleResult | None,
        error: BaseException | None,
    ) -> None:
        name = cycle.name
        last_error = None if result is not None else str(error)
        try:
            if result is None:
                logger.warning("Hub cycle %s failed: %s", name, last_error)
            else:
                self._state.merge(
                    name, result, registry=self._registry[0], replace_globals=True
                )
                for line in result.log_lines:
                    logger.info("%s", line)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("Hub cycle %s: merge failed", name)
        finally:
            self._cycle_runner.mark_done(name)
            self._state.update_cycle(
                name, running=False, last_run=self._clock(), last_error=last_error
            )
        self._publish()
        if result is not None:
            for source in result.refresh:
                self.refresh(source)

    # ------------------------------------------------------------------ actions

    def run_action(
        self,
        action_id: str,
        key: IssueKey | None = None,
        repo: RepoName | None = None,
    ) -> Future[ActionResult]:
        """Run an action on the action pool.

        Returns:
            A future resolving to the action's result once it is merged and
            published; ``ok=False`` for an unknown action or one that raised.
        """
        action = self._actions.get(action_id)
        if action is None:
            return _resolved(
                ActionResult(ok=False, message=f"unknown action {action_id}")
            )
        snapshot = self._snapshot
        row = next((r for r in snapshot.scope_rows if r.key == key), None)
        ctx = ActionContext(
            options=self._options,
            settings=self._store.snapshot(),
            registry=self._registry[0],
            snapshot=snapshot,
            repo=repo,
        )
        future: Future[ActionResult] = Future()
        self._action_workers.submit(self._run_action, action, ctx, row, future)
        return future

    def _run_action(
        self,
        action: Action,
        ctx: ActionContext,
        row: RowView | None,
        future: Future[ActionResult],
    ) -> None:
        try:
            result = action.run(ctx, row)
        except Exception as exc:  # pylint: disable=broad-exception-caught
            logger.warning("Hub action %s failed: %s", action.id, exc)
            result = ActionResult(ok=False, message=str(exc))
        self._publish_workers.submit(self._finish_action, result, future)

    def _finish_action(
        self, result: ActionResult, future: Future[ActionResult]
    ) -> None:
        try:
            self._state.merge(
                None, result, registry=self._registry[0], replace_globals=False
            )
            self._publish()
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("Hub action result: merge failed")
        finally:
            future.set_result(result)
        for name, full in result.refresh.items():
            self.refresh(name, full)

    # ------------------------------------------------------------------ settings

    def set_filters(self, filters: Filters) -> Future[None]:
        """Save the filters and re-publish without a poll.

        Returns:
            A future resolving once the re-publish ran.
        """
        self._store.update("filters", lambda _old: filters.to_dict(), notify=False)
        return self._publish_workers.submit(self._publish)

    def set_view_mode(self, mode_id: str) -> Future[None]:
        """Save the view mode and re-publish without a poll.

        Returns:
            A future resolving once the re-publish ran.
        """
        self._store.update("view_mode", lambda _old: mode_id, notify=False)
        return self._publish_workers.submit(self._publish)

    @staticmethod
    def _shown_repos(registry: RepoRegistry, settings: Settings) -> set[RepoName]:
        return {
            ref.name for ref in registry.refs if settings.get(f"repos.{ref.name}.show")
        }

    def _on_settings_change(self, path: str, old: Any, new: Any) -> None:
        """Re-publish; refresh ``issue_cache`` for a newly shown repo; stop cycles."""
        del path, old, new
        self._publish_workers.submit(self._publish)
        registry = self._registry[0]
        settings = self._store.snapshot()
        shown_now = self._shown_repos(registry, settings)
        if shown_now - self._shown and ISSUE_CACHE in self._sources:
            self.refresh(ISSUE_CACHE)
        self._shown = shown_now
        self._cycle_runner.stop_empty(
            {
                cycle.name: cycle_repos(cycle.toggle, registry, settings, self._options)
                for cycle in self._cycles
            }
        )

    # ------------------------------------------------------------------ publish

    def _publish(self) -> None:
        """Build and hand out a snapshot; never raises (keeps the previous one)."""
        try:
            registry, config_error = self._registry
            inputs = PublishInputs(
                state=self._state.view(),
                registry=registry,
                config_error=config_error,
                settings=self._store.snapshot(),
                options=self._options,
                now=self._clock(),
            )
            snapshot, first_seen = build_snapshot(inputs, self._registries)
            self._state.record_first_seen(first_seen)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("Hub publish failed; keeping the previous snapshot")
            return
        self._snapshot = snapshot
        with self._sched_lock:
            self._active_keys = frozenset(
                row.key for row in snapshot.scope_rows if "active" in row.selected_by
            )
        try:
            self._on_snapshot(snapshot)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("Hub on_snapshot callback failed")
