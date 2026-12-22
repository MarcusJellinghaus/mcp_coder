"""Engine factory: wires the registries into a ``HubEngine`` (D-24).

The registry lists are read as module attributes at call time, so a test can
monkeypatch them before building an engine.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterable, Mapping, Sequence
from contextlib import ExitStack
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from mcp_coder.config.label_config import load_label_catalogue
from mcp_coder.jenkins_operations.log_cache import LogCache, open_log_cache
from mcp_coder.mcp_workspace_github import IssueData

from . import (
    actions,
    assess,
    columns,
    cycles,
    footer,
    groups,
    instance,
    links,
    log_handlers,
    rows,
    sources,
)
from . import view_modes as view_modes_module
from .engine import HubEngine, RegistryProvider
from .favourite_entries import LOCAL_FAVOURITES_KEY
from .model import HubSnapshot, IssueKey
from .options import HubOptions
from .rate_budget import BudgetIntervalPolicy, utc_now
from .repos import RegistryLoader
from .rows.favourites import format_key
from .settings import MemorySettingsStore, SettingsStore, default_settings_path
from .sources.base import FactSource
from .sources.build_refresh import BuildRefreshSource
from .sources.issue_cache import IssueCacheSource
from .sources.jenkins import JenkinsSource
from .sources.log_growth import QUIET_AFTER
from .sources.pr_health import PrHealthSource
from .sources.rate_limit import RateLimitSource
from .sources.sessions import SessionsSource

WATCH_OVERRIDES: Mapping[str, Any] = {
    "view_mode": "active",
    "filters.show_bot": True,
    "filters.show_human": True,
    "filters.show_unassigned": True,
    "filters.show_favourites": True,
    "column_filters": {},
    "prs.unlinked": "none",
}
"""Settings a watch engine sets in memory before it is built, whatever ``hub.json`` holds."""


class WatchScope:
    """The watched issue keys of a watch engine; the single source of them.

    Thread-safe: sources read ``keys()`` from their poll threads. ``set_keys``
    has one caller at a time (the front end).

    ``set_keys`` writes ``favourites.local`` and every configured repo's
    ``repos.<name>.show`` through ``store.update``; once the engine has
    started, its change handler re-publishes and refreshes the issue cache of
    newly shown repos. Nothing is written when the canonical set is unchanged:
    the engine prunes closed keys from ``favourites.local`` on full publishes,
    and writing them back would loop. ``keys()`` never reads
    ``favourites.local``.

    An empty set is all-builds mode: ``favourites.local`` is ``[]`` and Show is
    on only for the repos with an ``executor_job_path``. A non-empty set whose
    keys are all of unconfigured repos keeps the previous state; only those
    keys are returned.

    Known limit: Show is written only for the repos in the registry when
    ``set_keys`` is called. A repo that ``RegistryLoader`` picks up from
    ``config.toml`` during a watch keeps the built-in Show default and is not
    limited to the watched set; nothing re-applies on a registry change.
    """

    def __init__(self, store: SettingsStore, registry: RegistryProvider) -> None:
        """Hold no keys until the first ``set_keys``, which always writes."""
        self._store = store
        self._registry = registry
        self._lock = threading.Lock()
        self._keys: frozenset[IssueKey] | None = None

    def keys(self) -> frozenset[IssueKey]:
        """Return the watched keys (registry spelling); empty before ``set_keys``."""
        with self._lock:
            return self._keys if self._keys is not None else frozenset()

    def set_keys(self, keys: Iterable[IssueKey]) -> frozenset[IssueKey]:
        """Set the watched keys; return the keys whose repo is not configured.

        Returns:
            The given keys of unconfigured repos, as given.
        """
        registry = self._registry()[0]
        given = list(keys)
        canon: set[IssueKey] = set()
        unknown: set[IssueKey] = set()
        for key in given:
            mapped = registry.canonical_key(*key)
            if mapped is None:
                unknown.add(key)
            else:
                canon.add(mapped)
        if given and not canon:
            return frozenset(unknown)
        watched = frozenset(canon)
        with self._lock:
            if watched == self._keys:
                return frozenset(unknown)
            self._keys = watched
        if watched:
            shown = {repo for repo, _ in watched}
        else:
            shown = {ref.full_name for ref in registry.refs if ref.executor_job_path}
        favourites = sorted(format_key(key) for key in watched)
        self._store.update(LOCAL_FAVOURITES_KEY, _constant(favourites))
        for ref in registry.refs:
            self._store.update(
                f"repos.{ref.name}.show", _constant(ref.full_name in shown)
            )
        return frozenset(unknown)


def _constant(value: object) -> Callable[[object], object]:
    """Return a ``SettingsStore.update`` function that ignores the old value."""
    return lambda _old: value


def build_engine(
    options: HubOptions,
    on_snapshot: Callable[[HubSnapshot], None],
    *,
    settings_path: Path | None = None,
    registry_provider: RegistryProvider | None = None,
    single_instance: bool = False,
    lock_path: Path | None = None,
) -> HubEngine:
    """Build an engine from the registered sources, cycles and stages.

    With ``single_instance`` the hub lock (``lock_path``, default: the user's
    ``hub.lock``) is taken first, so a second hub fails with ``FileLockTimeout``
    before it touches ``hub.log``; ``HubEngine.stop`` releases it. A failed
    build releases it too.

    Returns:
        The engine, not started; ``hub.json`` is loaded from ``settings_path``
        (default: the user's ``hub.json``), the repo registry from
        ``registry_provider`` (default: config.toml through a
        ``RegistryLoader``, re-read when its mtime changes); the ``LOG_HANDLERS`` are
        built in ``order`` from the loaded settings.
    """
    resources = ExitStack()
    try:
        if single_instance:
            instance.hold_instance_lock(
                resources,
                lock_path if lock_path is not None else instance.default_lock_path(),
            )
        return _build(options, on_snapshot, settings_path, registry_provider, resources)
    except BaseException:
        resources.close()
        raise


def _build(
    options: HubOptions,
    on_snapshot: Callable[[HubSnapshot], None],
    settings_path: Path | None,
    registry_provider: RegistryProvider | None,
    resources: ExitStack,
) -> HubEngine:
    """Load the settings and build the log handlers and the engine.

    The store's ``hub-settings`` writer is started here; ``resources`` closes
    it, so a failed build ends the thread.

    Returns:
        The engine, owning ``resources``.
    """
    store = SettingsStore(
        settings_path if settings_path is not None else default_settings_path()
    )
    store.start_writer()
    resources.callback(store.close)
    handlers = log_handlers.build_log_handlers(
        log_handlers.LOG_HANDLERS, store.snapshot()
    )
    return HubEngine(
        options=options,
        sources=list(sources.SOURCES),
        cycles=list(cycles.CYCLES),
        selectors=list(rows.ROW_SELECTORS),
        contributors=list(assess.CONTRIBUTORS),
        view_modes=list(view_modes_module.VIEW_MODES),
        columns=list(columns.COLUMNS),
        link_builders=list(links.LINK_INDEX_BUILDERS),
        grouper=groups.GROUPER,
        actions=list(actions.ACTIONS),
        segments=list(footer.SEGMENTS),
        settings=store,
        on_snapshot=on_snapshot,
        registry=(
            registry_provider
            if registry_provider is not None
            else RegistryLoader().current
        ),
        interval_policy=BudgetIntervalPolicy(),
        log_handlers=handlers,
        resources=resources,
    )


def pr_created_filter() -> Callable[[IssueKey, IssueData], bool]:
    """Return the PR-health filter: the issue carries the ``pr_created`` status label.

    The label name is read from the labels config once, here.
    """
    name = load_label_catalogue().by_id("pr_created").name

    def select(key: IssueKey, issue: IssueData) -> bool:
        del key
        return name in issue["labels"]

    return select


def _shared_cache(cache: LogCache) -> Callable[[], LogCache]:
    """Return a log cache factory that always returns ``cache``."""

    def factory() -> LogCache:
        return cache

    return factory


def watch_sources(
    scope: WatchScope,
    *,
    clock: Callable[[], datetime] = utc_now,
    quiet_after: timedelta = QUIET_AFTER,
    log_cache: LogCache | None = None,
) -> list[FactSource]:
    """Return fresh source instances for a watch engine (no ``CpuSource``).

    Every source that takes ``keys`` reads ``scope.keys``; ``PrHealthSource``
    assesses only watched issues at the ``pr_created`` status. The one place a
    ``JenkinsSource`` is built for a watch: ``quiet_after`` is its stall
    threshold, ``log_cache`` (default: the user's cache, opened on first use)
    the cache it shares with the watch.
    """
    cache_factory = (
        _shared_cache(log_cache) if log_cache is not None else open_log_cache
    )
    return [
        IssueCacheSource(keys=scope.keys, launch_preview=False),
        SessionsSource(),
        RateLimitSource(clock=clock),
        PrHealthSource(clock=clock, keys=scope.keys, select=pr_created_filter()),
        JenkinsSource(
            clock=clock, quiet_after=quiet_after, log_cache_factory=cache_factory
        ),
        BuildRefreshSource(clock=clock, keys=scope.keys),
    ]


def build_watch_engine(
    on_snapshot: Callable[[HubSnapshot], None],
    *,
    settings_path: Path | None = None,
    registry_provider: RegistryProvider | None = None,
    sources: Callable[[WatchScope], Sequence[FactSource]] | None = None,
    clock: Callable[[], datetime] = utc_now,
    quiet_after: timedelta = QUIET_AFTER,
    log_cache: LogCache | None = None,
) -> tuple[HubEngine, WatchScope]:
    """Build a headless, read-only engine (D-31); call ``scope.set_keys`` before ``start``.

    No cycles, no actions, no log handlers, no single-instance lock;
    ``hub.json`` (``settings_path``, default: the user's) is read once into a
    ``MemorySettingsStore`` and never written. ``WATCH_OVERRIDES`` are applied
    before the engine is built, as the engine reads ``view_mode`` in its
    constructor. ``sources`` (default: ``watch_sources`` with ``clock``,
    ``quiet_after`` and ``log_cache``) is called with the new scope and
    returns the engine's sources.

    ``engine.start()`` still lowers the root logger level and installs the
    warn-once filter; console output goes to stderr. With no log handlers,
    settings notices reach the console only.

    Returns:
        The engine, not started, and the scope holding its watched keys.
    """
    store = MemorySettingsStore(
        settings_path if settings_path is not None else default_settings_path()
    )
    for path, value in WATCH_OVERRIDES.items():
        store.update(path, _constant(value))
    registry = (
        registry_provider if registry_provider is not None else RegistryLoader().current
    )
    scope = WatchScope(store, registry)
    engine = HubEngine(
        options=HubOptions(),
        sources=(
            list(sources(scope))
            if sources is not None
            else watch_sources(
                scope, clock=clock, quiet_after=quiet_after, log_cache=log_cache
            )
        ),
        cycles=[],
        selectors=list(rows.ROW_SELECTORS),
        contributors=list(assess.CONTRIBUTORS),
        view_modes=list(view_modes_module.VIEW_MODES),
        columns=list(columns.COLUMNS),
        link_builders=list(links.LINK_INDEX_BUILDERS),
        grouper=groups.GROUPER,
        actions=[],
        segments=list(footer.SEGMENTS),
        settings=store,
        on_snapshot=on_snapshot,
        clock=clock,
        registry=registry,
        interval_policy=BudgetIntervalPolicy(),
    )
    return engine, scope
