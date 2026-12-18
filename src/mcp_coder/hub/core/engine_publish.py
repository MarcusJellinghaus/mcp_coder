"""Rate-limit pause and snapshot publishing of the hub engine."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta

from mcp_coder.mcp_workspace_github import GitHubRateLimitError
from mcp_coder.workflow_utils.rate_limit import log_rate_limit_stop

from .cycles.base import Cycle, TriggeredCycle, cycle_repos
from .engine_actions import as_utc
from .engine_cycles import CycleRunner
from .favourite_entries import LOCAL_FAVOURITES_KEY, clean_local_favourites
from .launch_notices import log_launch_changes
from .model import HubSnapshot, IssueKey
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
from .repos import RepoRegistry
from .rows.favourites import prune_local_favourites
from .settings import SettingsStore
from .sources.open_prs import (
    COMMENTS_HANDLED_KEY,
    clean_comments_handled,
    prune_comments_handled,
)
from .sources.pr_health import open_pr_numbers
from .state import EngineState

__all__ = ["EnginePublish"]

logger = logging.getLogger(__name__)

RATE_LIMIT_PAUSE = timedelta(minutes=5)
"""Pause length when a rate limit carries no reset time."""

BUILD_MESSAGE = "build_snapshot %.0f ms wall, %.0f ms CPU, %d issues"
"""DEBUG line per full build; the issue count is what its cost scales with."""

_UNSET = object()
"""Marker of a triggered cycle without a recorded signature."""


class EnginePublish:
    """Rate-limit pause and snapshot publishing of ``HubEngine``.

    ``HubEngine.__init__`` sets the attributes annotated here.
    """

    _options: HubOptions
    _registries: Registries
    _store: SettingsStore
    _on_snapshot: Callable[[HubSnapshot], None]
    _clock: Callable[[], datetime]
    _cycles: list[Cycle]
    _state: EngineState
    _sched_lock: threading.Lock
    _intervals: dict[str, timedelta | None]
    _paused_until: datetime | None
    _active_keys: frozenset[IssueKey]
    _registry: tuple[RepoRegistry, str | None]
    _snapshot: HubSnapshot
    _last_full: FullBuild | None
    _signatures: dict[str, object]
    _cycle_runner: CycleRunner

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

    # ------------------------------------------------------------------ publish

    def _publish(self, footer_only: bool = False) -> None:
        """Build and hand out a snapshot; never raises (keeps the previous one).

        ``footer_only`` republishes the previous rows and groups with a fresh
        envelope and footer while the last full build's rows still hold
        (``rows_reusable``); otherwise, and always without it, the snapshot is
        built in full. After a full build every triggered cycle whose signature
        changed gets a run request (``_request_changed``). Every full build
        logs its wall and CPU time (``BUILD_MESSAGE``) at DEBUG; wall minus
        CPU is time spent waiting, mostly for the GIL.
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
                wall, cpu = time.perf_counter(), time.thread_time()
                snapshot, first_seen = build_snapshot(inputs, self._registries)
                logger.debug(
                    BUILD_MESSAGE,
                    (time.perf_counter() - wall) * 1000,
                    (time.thread_time() - cpu) * 1000,
                    len(inputs.state.issues),
                )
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
                self._prune_comments_handled(snapshot)
            except Exception:  # pylint: disable=broad-exception-caught
                logger.exception("Hub comments handled prune failed")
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

    def _prune_comments_handled(self, snapshot: HubSnapshot) -> None:
        """Drop stored handled watermarks of PRs a fetched open-PR list lacks.

        Same write pattern as ``_prune_local_favourites``: written only when
        something is dropped, with ``notify=False``, removing just the dropped
        keys from the current value so a mark made meanwhile survives.
        """
        current = clean_comments_handled(self._store.get(COMMENTS_HANDLED_KEY, {}))
        kept = prune_comments_handled(current, open_pr_numbers(snapshot))
        if kept == current:
            return
        dropped = set(current) - set(kept)
        self._store.update(
            COMMENTS_HANDLED_KEY,
            lambda old: {
                k: v for k, v in clean_comments_handled(old).items() if k not in dropped
            },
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
