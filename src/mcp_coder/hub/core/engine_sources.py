"""Source scheduling of the hub engine.

The ``hub-source`` pool (4 workers), reruns, waiters and followers. Merge and
publish run on the engine's publish worker.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Mapping
from concurrent.futures import Future
from datetime import datetime, timedelta
from typing import Protocol

from mcp_coder.mcp_workspace_github import GitHubRateLimitError
from mcp_coder.workflow_utils.rate_limit import as_rate_limit

from .engine_futures import combine, resolved
from .model import HubSnapshot, IssueKey
from .publish import FOOTER_ONLY_SOURCES
from .repos import RepoRegistry
from .results import RefreshOutcome, SourceResult
from .scheduler import IntervalPolicy, ItemState, current_intervals, due, wake_time
from .settings import Settings
from .sources.base import FactSource, PollContext
from .state import EngineState
from .workers import DaemonWorkers

__all__ = ["SourceRunner"]

logger = logging.getLogger(__name__)


class PublishFn(Protocol):
    """The engine's publish; ``footer_only`` asks to keep the previous rows if they hold."""

    def __call__(self, *, footer_only: bool = False) -> None: ...


class SourceRunner:  # pylint: disable=too-many-instance-attributes
    """Polls sources on ``hub-source`` (4 workers); queues re-runs; starts followers."""

    def __init__(  # pylint: disable=too-many-arguments
        self,
        sources: Mapping[str, FactSource],
        items: Mapping[str, ItemState],
        state: EngineState,
        publish_workers: DaemonWorkers,
        sched_lock: threading.Lock,
        *,
        clock: Callable[[], datetime],
        policy: IntervalPolicy,
        registry: Callable[[], RepoRegistry],
        settings: Callable[[], Settings],
        snapshot: Callable[[], HubSnapshot],
        active_keys: Callable[[], frozenset[IssueKey]],
        publish: PublishFn,
        active_pause: Callable[[datetime], datetime | None],
        pause: Callable[[GitHubRateLimitError], None],
    ) -> None:
        self._sources = sources
        self._items = items
        self._github = frozenset(s.name for s in sources.values() if s.cost == "github")
        self._state = state
        self._publish_workers = publish_workers
        self._lock = sched_lock
        self._clock = clock
        self._policy = policy
        self._registry = registry
        self._settings = settings
        self._snapshot = snapshot
        self._active_keys = active_keys
        self._publish = publish
        self._active_pause = active_pause
        self._pause = pause
        self._workers = DaemonWorkers("hub-source", 4)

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
        if source is not None and source not in self._sources:
            return resolved(RefreshOutcome.ERROR)
        if source is not None:
            names = [source]
        else:
            settings = self._settings()
            names = [s.name for s in self._sources.values() if s.enabled(settings)]
        subs: list[Future[RefreshOutcome]] = []
        for name in names:
            sub: Future[RefreshOutcome] = Future()
            subs.append(sub)
            self.start_source(name, full=full, waiters=[sub])
        return combine(subs)

    def due_locked(
        self,
        intervals: Mapping[str, timedelta | None],
        now: datetime,
        *,
        paused: bool,
    ) -> list[str]:
        """Return the due sources; the caller holds the scheduler lock.

        A source's optional ``wake_at()`` time makes it due like a cycle's
        (``scheduler.due``), but only while its current interval is set and
        not longer than its own ``interval``: a budget stretch ignores wakes.
        """
        wakes: dict[str, datetime | None] = {}
        for name, source in self._sources.items():
            interval = intervals.get(name)
            if interval is not None and interval <= source.interval:
                wakes[name] = wake_time(source)
        return due(
            self._items,
            intervals,
            now,
            paused=paused,
            github=self._github,
            wakes=wakes,
        )

    def add_forced(self, marks: Mapping[str, frozenset[IssueKey]]) -> None:
        """Add force marks; the source's next run takes them. Unknown names are ignored."""
        with self._lock:
            for name, keys in marks.items():
                item = self._items.get(name)
                if item is not None and keys:
                    item.forced |= keys

    def start_source(
        self, name: str, *, full: bool, waiters: list[Future[RefreshOutcome]]
    ) -> None:
        """Start the source, or queue one re-run when it is running.

        A started run takes the source's force marks. During a rate-limit
        pause a ``github`` source does not start; its waiters resolve to
        ``PAUSED`` at once and its force marks stay.
        """
        now = self._clock()
        if name in self._github and self._active_pause(now) is not None:
            for waiter in waiters:
                if not waiter.done():
                    waiter.set_result(RefreshOutcome.PAUSED)
            return
        with self._lock:
            item = self._items[name]
            if item.running:
                item.rerun = True
                item.rerun_full = item.rerun_full or full
                item.next_waiters.extend(waiters)
                return
            item.running = True
            item.last_started = now
            item.waiters = list(waiters)
            forced, item.forced = item.forced, frozenset()
            active_keys = self._active_keys()
        self._state.update_source(name, running=True, last_started=now)
        ctx = PollContext(
            repos=self._registry(),
            settings=self._settings(),
            snapshot=self._snapshot(),
            active_keys=active_keys,
            full=full,
            forced=forced,
        )
        self._workers.submit(self._run_source, name, ctx)

    def shutdown(self, timeout: float) -> None:
        """Shut down the ``hub-source`` workers, waiting up to ``timeout`` seconds."""
        self._workers.shutdown(timeout)

    def _run_source(self, name: str, ctx: PollContext) -> None:
        """Poll on a source worker; hand the outcome to the publish worker.

        The run's force marks (``ctx.forced``) go along, for a put-back.
        """
        result: SourceResult | None = None
        error: BaseException | None = None
        try:
            result = self._sources[name].poll(ctx)
        except Exception as exc:  # pylint: disable=broad-exception-caught
            error = exc
        self._publish_workers.submit(
            self._finish_source, name, result, error, ctx.forced
        )

    def _finish_source(
        self,
        name: str,
        result: SourceResult | None,
        error: BaseException | None,
        forced: frozenset[IssueKey],
    ) -> None:
        """Merge (or mark the failure), reset the bookkeeping, publish, resolve.

        The run's force marks (``forced``) are put back unless the outcome is
        ``DONE``, so the next run re-checks those keys. A successful poll of a
        ``FOOTER_ONLY_SOURCES`` source that carries nothing but global facts
        asks for a footer-only publish.
        """
        outcome = RefreshOutcome.ERROR
        try:
            now = self._clock()
            if result is None:
                message = str(error)
                rate_limit = as_rate_limit(error) if error is not None else None
                if rate_limit is not None:
                    self._pause(rate_limit)
                logger.warning("Hub source %s failed: %s", name, message)
                self._state.mark_error(name, message)
                self._state.update_source(name, last_error=message)
            else:
                self._state.merge(
                    name, result, registry=self._registry(), replace_globals=False
                )
                self._state.update_source(name, last_ok=now, last_error=None)
                outcome = RefreshOutcome.DONE
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("Hub source %s: merge failed", name)
            outcome = RefreshOutcome.ERROR
        finally:
            put_back = forced if outcome is not RefreshOutcome.DONE else frozenset()
            waiters, rerun = self._release_source(name, put_back)
        footer_only = (
            outcome is RefreshOutcome.DONE
            and name in FOOTER_ONLY_SOURCES
            and result is not None
            and result == SourceResult(global_facts=result.global_facts)
        )
        self._publish(footer_only=footer_only)
        for waiter in waiters:
            if not waiter.done():
                waiter.set_result(outcome)
        if rerun is not None:
            self.start_source(name, full=rerun[0], waiters=rerun[1])
        if outcome is RefreshOutcome.DONE:
            self._trigger_followers(name)

    def _release_source(
        self, name: str, put_back: frozenset[IssueKey]
    ) -> tuple[
        list[Future[RefreshOutcome]],
        tuple[bool, list[Future[RefreshOutcome]]] | None,
    ]:
        """Mark the source not running; add ``put_back`` to its force marks.

        The marks are added before the queued re-run is read, so that re-run
        takes them.

        Returns:
            The waiters of the ended run, and ``(full, waiters)`` of the queued
            re-run (``None`` when none is queued).
        """
        rerun: tuple[bool, list[Future[RefreshOutcome]]] | None = None
        with self._lock:
            item = self._items[name]
            item.running = False
            item.forced |= put_back
            waiters, item.waiters = item.waiters, []
            if item.rerun:
                rerun = (item.rerun_full, item.next_waiters)
                item.rerun, item.rerun_full, item.next_waiters = False, False, []
        self._state.update_source(name, running=False)
        return waiters, rerun

    def _trigger_followers(self, name: str) -> None:
        """Start the followers of ``name``; one paused by the policy is skipped."""
        settings = self._settings()
        for follower in self._sources.values():
            if name not in follower.after or not follower.enabled(settings):
                continue
            intervals = current_intervals([follower], self._policy, self._snapshot())
            if intervals[follower.name] is None:
                continue
            self.start_source(follower.name, full=False, waiters=[])
