"""Hub engine: schedules sources and cycles, runs actions and publishes snapshots.

Threads: one scheduler loop calls ``tick()``; sources (4 workers), actions
(2 workers), long-running actions (2 workers) and one worker per cycle do the
work; one publish worker merges every result and runs every publish, so
callers never block.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import Future
from contextlib import ExitStack
from datetime import datetime, timedelta
from typing import Any

from mcp_coder.mcp_workspace_github import GitHubRateLimitError
from mcp_coder.workflow_utils.rate_limit import as_rate_limit, log_rate_limit_stop

from . import warn_once
from .actions.base import Action, ActionContext
from .assess.base import RowContributor
from .columns.base import ColumnSpec
from .cycles.base import Cycle, CycleContext, TriggeredCycle, cycle_repos
from .engine_actions import ActionRunner, as_utc
from .engine_cycles import CycleRunner
from .engine_sources import SourceRunner
from .favourite_entries import LOCAL_FAVOURITES_KEY, clean_local_favourites
from .filters import (
    COLUMN_FILTERS_KEY,
    Filters,
    filterable_columns,
    merge_column_filters,
)
from .footer.base import FooterSegment
from .groups import Grouper
from .launch_notices import (
    apply_settings_notices,
    log_launch_changes,
    log_settings_problem,
)
from .links import LinkIndexBuilder
from .model import (
    HubSnapshot,
    IssueKey,
    RepoName,
    ViewMode,
    empty_snapshot,
)
from .options import HubOptions
from .publish import (
    FullBuild,
    PublishInputs,
    Registries,
    build_snapshot,
    footer_snapshot,
    full_build,
    reuse_previous,
    rows_reusable,
)
from .rate_budget import utc_now
from .repos import RepoRegistry
from .results import ActionResult, CycleResult, RefreshOutcome
from .rows.base import RowSelector
from .rows.favourites import prune_local_favourites, toggle_local_favourite
from .scheduler import IntervalPolicy, ItemState, current_intervals, next_due
from .settings import Settings, SettingsStore
from .sources.base import FactSource
from .sources.issue_cache import SOURCE_NAME as ISSUE_CACHE
from .sources.pr_health import SOURCE_NAME as PR_HEALTH
from .sources.pr_health import UNLINKED_KEY, open_pr_numbers
from .state import EngineState
from .view_modes import resolve_view_mode
from .workers import DaemonWorkers

__all__ = [
    "DefaultIntervalPolicy",
    "HubEngine",
    "IntervalPolicy",
    "RegistryProvider",
    "empty_registry",
]

logger = logging.getLogger(__name__)

RegistryProvider = Callable[[], tuple[RepoRegistry, str | None]]

RATE_LIMIT_PAUSE = timedelta(minutes=5)
"""Pause length when a rate limit carries no reset time."""

_UNSET = object()
"""Marker of a triggered cycle without a recorded signature."""


class DefaultIntervalPolicy:
    """Interval policy keeping every item's own ``interval``."""

    def interval_for(
        self, item: FactSource | Cycle, snapshot: HubSnapshot
    ) -> timedelta | None:
        """Return ``item.interval``."""
        del snapshot
        return item.interval


def empty_registry() -> tuple[RepoRegistry, str | None]:
    """Registry provider without repos and without a config error.

    Returns:
        An empty ``RepoRegistry`` and ``None``.
    """
    return RepoRegistry(), None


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
        clock: Callable[[], datetime] = utc_now,
        registry: RegistryProvider = empty_registry,
        interval_policy: IntervalPolicy | None = None,
        log_handlers: Mapping[str, logging.Handler] | None = None,
        tick_seconds: float = 1.0,
        stop_timeout: float = 2.0,
        resources: ExitStack | None = None,
    ) -> None:
        self._options = options
        self._resources = resources if resources is not None else ExitStack()
        self._policy: IntervalPolicy = (
            interval_policy if interval_policy is not None else DefaultIntervalPolicy()
        )
        self._log_handlers = dict(log_handlers or {})
        self._sources = {source.name: source for source in sources}
        self._cycles = list(cycles)
        self._columns = tuple(columns)
        self._registries = Registries(
            selectors=tuple(selectors),
            contributors=tuple(contributors),
            view_modes=tuple(view_modes),
            link_builders=tuple(link_builders),
            grouper=grouper,
            segments=tuple(segments),
            columns=self._columns,
            actions=tuple(actions),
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
        self._intervals: dict[str, timedelta | None] = {}
        self._paused_until: datetime | None = None
        self._active_keys: frozenset[IssueKey] = frozenset()
        self._registry: tuple[RepoRegistry, str | None] = (RepoRegistry(), None)
        # Scheduler only: the launch-defaults migration has not run yet.
        self._migration_pending = True
        self._shown: set[RepoName] = set()
        mode = resolve_view_mode(view_modes, settings.get("view_mode"))
        self._snapshot = empty_snapshot(mode, clock())
        # Publish worker only: the marks of the last full build.
        self._last_full: FullBuild | None = None
        # Publish worker only: the last signature of each triggered cycle.
        self._signatures: dict[str, object] = {}
        # Scheduler only: (registry, intervals, paused) of the last tick.
        self._tick_key: tuple[Any, ...] | None = None

        self._publish_workers = DaemonWorkers("hub-publish", 1)
        self._source_runner = SourceRunner(
            self._sources,
            self._items,
            self._state,
            self._publish_workers,
            self._sched_lock,
            clock=clock,
            policy=self._policy,
            registry=lambda: self._registry[0],
            settings=settings.snapshot,
            snapshot=lambda: self._snapshot,
            active_keys=lambda: self._active_keys,
            publish=self._publish,
            active_pause=self._active_pause,
            pause=self._pause,
        )
        self._action_runner = ActionRunner(
            actions,
            self._state,
            self._publish_workers,
            merge=self._merge_action,
            publish=self._publish,
            refresh=self.refresh,
            force=self._source_runner.add_forced,
        )
        self._cycle_runner = CycleRunner(self._cycles, self._cycle_done)
        self._stopping = threading.Event()
        self._thread: threading.Thread | None = None
        self._warn_once: warn_once.WarnOnceFilter | None = None
        self._root_level: int | None = None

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

    @property
    def log_handlers(self) -> Mapping[str, logging.Handler]:
        """The installed log handlers by ``LogHandlerSpec.id``."""
        return self._log_handlers

    # ------------------------------------------------------------------ life cycle

    def start(self) -> None:
        """Attach the log handlers and the warn-once filter, tick, start the loop.

        The root logger level is lowered to at most INFO first (``NOTSET`` is
        kept as is), so ``hub.log`` gets INFO records; ``stop`` restores it.
        Logs the settings load problem, if any, once the handlers are
        attached, so the notice reaches ``hub.log`` and the log view.
        """
        root = logging.getLogger()
        self._root_level = root.level
        if root.level != logging.NOTSET:
            root.setLevel(min(root.level, logging.INFO))
        for handler in self._log_handlers.values():
            root.addHandler(handler)
        log_settings_problem(self._store)
        self._warn_once = warn_once.install()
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
        """Stop the loop and join the cycles; join the other pools up to the timeout.

        The settings store is closed (pending ``hub.json`` writes flushed)
        right after the loop ends, before the cycles are joined.
        Sources, actions and publishes share one ``stop_timeout``; their
        daemon threads never block interpreter exit. Then the log handlers are
        detached and closed, the root level ``start`` changed is restored, the
        warn-once filter is removed and the engine's ``resources`` are closed
        (this releases the single-instance lock).
        """
        self._stopping.set()
        if self._thread is not None:
            self._thread.join()
        self._store.close()
        self._cycle_runner.stop_all()
        deadline = time.monotonic() + self._stop_timeout
        self._source_runner.shutdown(max(0.0, deadline - time.monotonic()))
        self._action_runner.shutdown(max(0.0, deadline - time.monotonic()))
        self._publish_workers.shutdown(max(0.0, deadline - time.monotonic()))
        root = logging.getLogger()
        for handler in self._log_handlers.values():
            try:
                root.removeHandler(handler)
                handler.close()
            except Exception:  # pylint: disable=broad-exception-caught
                logger.debug("Hub log handler: detach failed", exc_info=True)
        if self._root_level is not None:
            root.setLevel(self._root_level)
            self._root_level = None
        if self._warn_once is not None:
            warn_once.remove(self._warn_once)
            self._warn_once = None
        self._store.set_on_change(None)
        self._resources.close()

    # ------------------------------------------------------------------ scheduling

    def tick(self) -> None:
        """Reload the registry, re-evaluate the intervals, start due work.

        A changed registry, interval or pause state, or the end of a pause,
        submits a full publish: footer-only publishes rely on the last full
        build's inputs.

        The launch-defaults migration runs on the first registry read without
        a ``config_error``, before the registry is published to the cycles.
        """
        with self._tick_lock:
            now = self._clock()
            registry = self._registry_provider()
            self._migrate_launch_defaults(registry)
            self._registry = registry
            settings = self._store.snapshot()
            enabled = [s for s in self._sources.values() if s.enabled(settings)]
            intervals = current_intervals(enabled, self._policy, self._snapshot)
            cycle_intervals = current_intervals(
                self._cycles, self._policy, self._snapshot
            )
            all_intervals = {**cycle_intervals, **intervals}
            with self._sched_lock:
                self._intervals = all_intervals
                resumed = self._paused_until is not None and now >= self._paused_until
                if resumed:
                    self._paused_until = None
                paused = self._paused_until is not None
                names = self._source_runner.due_locked(intervals, now, paused=paused)
            # ``resumed`` also covers a pause no earlier tick saw (key unchanged).
            key = (self._registry, all_intervals, paused)
            changed = resumed or (self._tick_key is not None and key != self._tick_key)
            self._tick_key = key
            for name in names:
                self._source_runner.start_source(name, full=False, waiters=[])
            self._cycle_runner.start_due(
                now, cycle_intervals, self._make_cycle_ctx, paused=paused
            )
            with self._sched_lock:
                dues = {
                    name: next_due(item, intervals.get(name), now)
                    for name, item in self._items.items()
                }
            for name, when in dues.items():
                self._state.update_source(name, next_due=when)
            if changed:
                self._publish_workers.submit(self._publish)

    def _migrate_launch_defaults(
        self, registry: tuple[RepoRegistry, str | None]
    ) -> None:
        """Run the launch-defaults migration while it is pending.

        Called by ``tick`` only, before ``registry`` reaches any cycle: no
        cycle applies the per-repo default on to a repo the user never set.
        Stays pending while ``config.toml`` is unreadable or the migration
        raises.
        """
        if not self._migration_pending:
            return
        try:
            self._migration_pending = not apply_settings_notices(self._store, *registry)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("Hub settings notices failed")

    def _active_pause(self, now: datetime) -> datetime | None:
        """Return the end of the running rate-limit pause, ``None`` when none runs."""
        with self._sched_lock:
            until = self._paused_until
        return until if until is not None and now < until else None

    def _pause(self, exc: GitHubRateLimitError) -> None:
        """Pause ``github`` sources and every cycle until the reset (5 min if unknown).

        The stop line is logged once per pause.
        """
        now = self._clock()
        reset = exc.reset_at
        until = as_utc(reset) if reset is not None else now + RATE_LIMIT_PAUSE
        with self._sched_lock:
            old = self._paused_until
            active = old is not None and now < old
            self._paused_until = until if old is None else max(old, until)
        if not active:
            log_rate_limit_stop(exc)

    def refresh(
        self, source: str | None = None, full: bool = False
    ) -> Future[RefreshOutcome]:
        """Poll one source (or every enabled one) now, bypassing the policy.

        A running source queues one re-run that gets ``full`` too. During a
        rate-limit pause a ``github`` source is not polled.

        Returns:
            A future resolving to ``ERROR`` if any poll failed, else ``PAUSED``
            if any ``github`` source was skipped for the pause, else ``DONE``;
            an unknown source name resolves to ``ERROR`` at once.
        """
        return self._source_runner.refresh(source, full)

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
        """Merge (a rate limit pauses after the partial facts are merged), publish."""
        name = cycle.name
        last_error = None if result is not None else str(error)
        rate_limited = result is not None and result.rate_limit is not None
        try:
            if result is None:
                # On the cycle's own logger: a launch cycle's failure must
                # reach ``hub-launch.log``.
                logging.getLogger(getattr(cycle, "log_name", __name__)).warning(
                    "Hub cycle %s failed: %s", name, last_error
                )
                rate_limit = as_rate_limit(error) if error is not None else None
                if rate_limit is not None:
                    self._pause(rate_limit)
            else:
                self._state.merge(
                    name, result, registry=self._registry[0], replace_globals=True
                )
                for line in result.log_lines:
                    logger.info("%s", line)
                if result.rate_limit is not None:
                    self._pause(result.rate_limit)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("Hub cycle %s: merge failed", name)
        finally:
            self._cycle_runner.mark_done(name)
            self._state.update_cycle(
                name,
                running=False,
                last_run=self._clock(),
                last_error=last_error,
                rate_limited=rate_limited,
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
        """Run an action on its pool (``long_running`` → the long-running pool).

        A ``row`` action takes the row's slot (``RowMemory.busy`` = its
        ``busy_label``, published at once), a ``repo`` action the repo's slot;
        an action whose slot is taken is rejected and never submitted.

        Returns:
            A future resolving to the action's result once it is merged and
            published; ``ok=False`` for an unknown or rejected action or one
            that raised.
        """
        ctx = ActionContext(
            options=self._options,
            settings=self._store.snapshot(),
            registry=self._registry[0],
            snapshot=self._snapshot,
            repo=repo,
        )
        return self._action_runner.run(action_id, key, repo, ctx)

    def _merge_action(self, result: ActionResult) -> None:
        self._state.merge(
            None, result, registry=self._registry[0], replace_globals=False
        )

    # ------------------------------------------------------------------ settings

    def set_filters(self, filters: Filters) -> Future[None]:
        """Save the filters and re-publish without a poll.

        Returns:
            A future resolving once the re-publish ran.
        """
        self._store.update("filters", lambda _old: filters.to_dict(), notify=False)
        return self._publish_workers.submit(self._publish)

    def set_column_filters(self, mapping: Mapping[str, Sequence[str]]) -> Future[None]:
        """Save the column filters (registered columns only) and re-publish without a poll.

        ``mapping`` is the full set for the registered filterable columns: a registered
        column missing from it loses its filter, ``{}`` clears them all. Filters of columns
        not registered (dormant) are kept in ``hub.json``.

        Returns:
            A future resolving once the re-publish ran.
        """
        ids = frozenset(filterable_columns(self._columns))
        self._store.update(
            COLUMN_FILTERS_KEY,
            lambda old: merge_column_filters(old, mapping, ids),
            notify=False,
        )
        return self._publish_workers.submit(self._publish)

    def set_view_mode(self, mode_id: str) -> Future[None]:
        """Save the view mode and re-publish without a poll.

        Returns:
            A future resolving once the re-publish ran.
        """
        self._store.update("view_mode", lambda _old: mode_id, notify=False)
        return self._publish_workers.submit(self._publish)

    def set_local_favourite(self, key: IssueKey, on: bool) -> Future[None]:
        """Add (``on``) or remove a local favourite and re-publish without a poll.

        ``notify=False``: the change callback would refresh ``issue_cache`` and
        stop cycles, neither of which a favourite needs.

        Returns:
            A future resolving once the re-publish ran.
        """
        self._store.update(
            LOCAL_FAVOURITES_KEY,
            lambda old: toggle_local_favourite(old, key, on),
            notify=False,
        )
        return self._publish_workers.submit(self._publish)

    @staticmethod
    def _shown_repos(registry: RepoRegistry, settings: Settings) -> set[RepoName]:
        return {
            ref.name for ref in registry.refs if settings.get(f"repos.{ref.name}.show")
        }

    def _on_settings_change(self, path: str, old: Any, new: Any) -> None:
        """Re-publish; refresh ``issue_cache`` / ``pr_health`` as needed; stop cycles.

        ``issue_cache`` is refreshed for a newly shown repo, ``pr_health`` for a
        ``prs.unlinked`` change.
        """
        del old, new
        self._publish_workers.submit(self._publish)
        if path == UNLINKED_KEY and PR_HEALTH in self._sources:
            self.refresh(PR_HEALTH)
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

    def _publish(self, footer_only: bool = False) -> None:
        """Build and hand out a snapshot; never raises (keeps the previous one).

        ``footer_only`` republishes the previous rows and groups with a fresh
        envelope and footer while the last full build's rows still hold
        (``rows_reusable``); otherwise, and always without it, the snapshot is
        built in full. After a full build every triggered cycle whose signature
        changed gets a run request (``_request_changed``).
        """
        full = False
        try:
            registry, config_error = self._registry
            now = self._clock()
            with self._sched_lock:
                intervals = dict(self._intervals)
            inputs = PublishInputs(
                state=self._state.view(),
                registry=registry,
                config_error=config_error,
                settings=self._store.snapshot(),
                options=self._options,
                now=now,
                intervals=intervals,
                paused_until=self._active_pause(now),
                settings_problem=self._store.load_problem,
            )
            last = self._last_full
            if footer_only and last is not None and rows_reusable(last, inputs):
                snapshot = footer_snapshot(self._snapshot, inputs, self._registries)
            else:
                snapshot, first_seen = build_snapshot(inputs, self._registries)
                self._state.record_first_seen(first_seen)
                snapshot = reuse_previous(self._snapshot, snapshot)
                self._state.record_seen_active(
                    row.key
                    for row in snapshot.scope_rows
                    if "active" in row.selected_by
                    and snapshot.issues[row.key]["state"] == "open"
                )
                self._last_full = full_build(inputs)
                full = True
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("Hub publish failed; keeping the previous snapshot")
            return
        prev = self._snapshot
        self._snapshot = snapshot
        try:
            log_launch_changes(
                prev.launch_repos, snapshot.launch_repos, registry, inputs.settings
            )
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("Hub launch change notice failed")
        with self._sched_lock:
            self._active_keys = frozenset(
                row.key for row in snapshot.scope_rows if "active" in row.selected_by
            )
        if full:
            try:
                self._request_changed(snapshot, inputs)
            except Exception:  # pylint: disable=broad-exception-caught
                logger.exception("Hub cycle signature check failed")
            try:
                self._prune_local_favourites(snapshot, registry)
            except Exception:  # pylint: disable=broad-exception-caught
                logger.exception("Hub local favourites prune failed")
        try:
            self._on_snapshot(snapshot)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("Hub on_snapshot callback failed")

    def _prune_local_favourites(
        self, snapshot: HubSnapshot, registry: RepoRegistry
    ) -> None:
        """Drop stored local favourites whose issue is closed or gone, no open PR.

        Writes only when the list changed, with ``notify=False`` and no
        re-publish: a pruned key is no row, and full builds come often. The
        write removes just the dropped entries from the current list, so an
        add made meanwhile survives.
        """
        current = clean_local_favourites(self._store.get(LOCAL_FAVOURITES_KEY, []))
        kept = prune_local_favourites(
            current, snapshot, registry, open_pr_numbers(snapshot)
        )
        if kept == current:
            return
        dropped = set(current) - set(kept)
        self._store.update(
            LOCAL_FAVOURITES_KEY,
            lambda old: [e for e in clean_local_favourites(old) if e not in dropped],
            notify=False,
        )

    def _request_changed(self, snapshot: HubSnapshot, inputs: PublishInputs) -> None:
        """Request a run of every triggered cycle whose signature changed.

        The signature is ``(cycle_repos, cycle.signature(...))``, so a settings
        or toggle change that changes the repo set requests a run too. The
        first publish only records it.
        """
        for cycle in self._cycles:
            if not isinstance(cycle, TriggeredCycle):
                continue
            repos = cycle_repos(
                cycle.toggle, inputs.registry, inputs.settings, self._options
            )
            sig = (repos, cycle.signature(snapshot, repos, inputs.registry))
            old = self._signatures.get(cycle.name, _UNSET)
            self._signatures[cycle.name] = sig
            if old is not _UNSET and old != sig:
                self._cycle_runner.request(cycle.name, inputs.now)
