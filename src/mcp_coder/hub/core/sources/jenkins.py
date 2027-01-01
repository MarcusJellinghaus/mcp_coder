"""``jenkins`` source: the builds of each issue and the server's executors.

Per poll: ``get_executor_summary`` first, then one ``get_builds_overview`` over
the distinct ``executor_job_path``s of the shown repos. A client error
(``JenkinsError``) propagates, so the engine marks ``JENKINS`` and
``EXECUTORS`` with the error. Without credentials ``EXECUTORS`` is
``Fact(None)``: not configured, no error. Imports only from
``jenkins_operations``, never ``jenkins_tools``.

Finished builds: a build that finished after the baseline (the first poll of
its job path) gets its console log read once; the label the log ended on
overlays the cached labels (``pending_label``) until a GitHub read taken after
the build's end holds it. For a result in ``PROBLEM_STATUSES`` the log's
matched lines, scrubbed, become the build's excerpt and the key's
``build_excerpt`` memory. Such builds are published as ``FINISHED_BUILDS``
for ``KEEP_FINISHED`` after their end.

Started builds: an ``(issue, step)`` pair that is queued or running and was not
seen by the previous poll is published as ``STARTED_BUILDS`` while it stays
queued or running. Pairs already there on the first poll of their job path are
baseline only.

Log growth: each issue's newest running build, when it has a display name of
its own (not waiting for an agent), gets its console log checked for
growth every ``CHECK_EVERY`` (``LogGrowth``); the tail and since when the log
is quiet travel as ``JenkinsPart.log_tail``. Progress errors are logged and
never fail the source.

Nodes: ``JobNodes`` reads which agents each shown job path's newest finished
build ran on; ``JenkinsExecutors.repo_nodes`` carries them per repo.

Response time: ``get_executor_summary`` is timed; the last ``POLL_HISTORY``
polls (``None`` = failed poll) are kept in a ``PollHistory`` the published
``JenkinsExecutors.polls`` refers to. It is cleared when the client is rebuilt.
"""

from __future__ import annotations

import dataclasses
import logging
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import partial
from typing import Any, Literal

from mcp_coder.jenkins_operations.builds import (
    PROBLEM_STATUSES,
    build_end,
    changed_builds,
)
from mcp_coder.jenkins_operations.client import (
    JenkinsClient,
    create_jenkins_client,
)
from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.jenkins_operations.console_log import (
    IssueRead,
    LogExcerpt,
    current_status,
    read_log,
)
from mcp_coder.jenkins_operations.executor import (
    BuildName,
    is_unnamed,
    parse_build,
    parse_build_name,
)
from mcp_coder.jenkins_operations.log_cache import LogCache, open_log_cache
from mcp_coder.jenkins_operations.models import BuildInfo, ExecutorSummary
from mcp_coder.utils import user_config

from ..memory import BuildExcerpt, PendingLabel, RowMemory
from ..model import Fact, IssueKey, PartKey, RepoName
from ..rate_budget import utc_now
from ..redaction import scrub_text
from ..repos import RepoRegistry
from ..results import MemoryUpdate, SourceResult
from ..settings import Settings
from .base import PollContext
from .job_nodes import JobNodes
from .log_growth import QUIET_AFTER, BuildKey, LogGrowth, LogTail

logger = logging.getLogger(__name__)

SOURCE_NAME = "jenkins"
RECENT_LIMIT = 50
"""Newest finished builds requested per job path."""
KEEP_FINISHED = timedelta(hours=2)
"""How long a finished build stays in ``FINISHED_BUILDS`` after its end."""

_NOT_FINISHED = ("running", "unknown")

POLL_HISTORY = 30
"""Polls kept for the footer's response-time statistics."""


class PollHistory:
    """Response times of the last ``POLL_HISTORY`` polls, oldest first, in ms.

    ``None`` = a failed poll. Owned and written by the ``jenkins`` source only.

    Live object: the published ``JenkinsExecutors`` holds a reference to it, and
    the engine keeps that value when a poll raises, so polls that fail during an
    outage are visible to the footer. ``values`` is an immutable tuple replaced
    as a whole on each change (one reference swap), so a reader on another
    thread always sees a consistent history.
    """

    def __init__(self) -> None:
        self.values: tuple[float | None, ...] = ()

    def append(self, ms: float | None) -> None:
        """Add one poll; keep the newest ``POLL_HISTORY``."""
        self.values = (*self.values, ms)[-POLL_HISTORY:]

    def clear(self) -> None:
        """Forget every poll."""
        self.values = ()


@dataclass(frozen=True)
class JenkinsPart:
    """The builds of one issue in one poll."""

    newest: BuildInfo | None
    """Newest build of the issue; ``None`` while it only waits in the queue."""
    finished_by_step: Mapping[str, BuildInfo]
    """Newest finished build per step."""
    queued: frozenset[str]
    """Steps of the queue items naming the issue."""
    running: BuildInfo | None
    """Newest running build of the issue, also when a newer build already ended."""
    log_tail: LogTail | None = None
    """Log tail of ``running``; ``None`` before its first check or without one."""


@dataclass(frozen=True)
class JenkinsExecutors:
    """Executors and queue of the server, plus the build waiting for an agent."""

    summary: ExecutorSummary
    waiting: BuildInfo | None
    """Oldest running build still without a display name of its own."""
    capacity: int | None = None
    """Configured ``coordinator.executor_capacity``; ``None`` when unset or invalid."""
    polls: PollHistory | None = field(default=None, compare=False)
    """The source's live poll history; read ``polls.values`` once per render.

    Not compared: it is the same live object across polls, so equality of two
    published values must not depend on it.
    """
    repo_nodes: tuple[tuple[RepoName, frozenset[str] | None], ...] = ()
    """Agent nodes of each repo with an ``executor_job_path``, in registry order.

    ``None``: not known. An empty set: known, no agent (built-in node only).
    """


JENKINS: PartKey[JenkinsPart] = PartKey(SOURCE_NAME)
EXECUTORS: PartKey[JenkinsExecutors] = PartKey("executors")
"""Global fact; ``Fact(None)`` without error means Jenkins is not configured."""


@dataclass(frozen=True)
class FinishedBuild:
    """A build of an issue that finished after the baseline."""

    key: IssueKey
    build: BuildInfo
    log_label: str | None
    """Label the build's console log ended on; ``None`` without one or unread."""
    excerpt: LogExcerpt | None = None
    """Scrubbed matched lines; only for a result in ``PROBLEM_STATUSES``."""


FINISHED_BUILDS: PartKey[tuple[FinishedBuild, ...]] = PartKey("finished_builds")
"""Global fact: builds that finished after the baseline, kept ``KEEP_FINISHED``."""


@dataclass(frozen=True)
class BuildList:
    """Every build of one poll and the job paths it listed."""

    paths: tuple[str, ...]
    builds: tuple[BuildInfo, ...]
    """As returned by ``get_builds_overview``, unfiltered."""


BUILD_LIST: PartKey[BuildList] = PartKey("build_list")
"""Global fact: the poll's build list (display names, counts, --since, all-builds mode)."""

StartKey = tuple[IssueKey, str]
"""``(issue key, step)`` of a queued or running build."""

STARTED_BUILDS: PartKey[frozenset[StartKey]] = PartKey("started_builds")
"""Global fact: queued / running ``(issue, step)`` pairs that appeared after the
baseline; a pair leaves once neither a queue item nor a running build of it is seen."""


def pending_update(
    new: FinishedBuild | None, *, last_fetched: datetime | None
) -> MemoryUpdate:
    """Return the memory update setting and clearing ``pending_label``.

    Args:
        new: The key's newest build that finished in this poll, or ``None``.
            Its log label (if any) becomes the ``pending_label``.
        last_fetched: When the issue's repo was last read from GitHub.

    Returns:
        The update: it sets the overlay of ``new``, then clears any overlay
        with a build end once a read (``refreshed_at`` or ``last_fetched``)
        taken after that end holds the build's label change.
    """

    def update(memory: RowMemory) -> RowMemory:
        if new is not None and new.log_label:
            memory = dataclasses.replace(
                memory,
                pending_label=PendingLabel(
                    new.log_label,
                    (new.build.job_path, new.build.number),
                    build_end(new.build),
                ),
            )
        pending = memory.pending_label
        if pending is None or pending.build_end is None:
            return memory
        reads = [t for t in (memory.refreshed_at, last_fetched) if t is not None]
        read_at = max(reads, default=None)
        merged = current_status(
            pending.label, pending.build_end, IssueRead([], False, None), read_at
        )
        if merged == [pending.label]:
            return memory
        return dataclasses.replace(memory, pending_label=None)

    return update


def excerpt_update(new: FinishedBuild | None) -> MemoryUpdate:
    """Return the memory update setting ``build_excerpt``.

    Args:
        new: The key's newest build that finished in this poll, or ``None``.

    Returns:
        The identity unless ``new`` has an excerpt; then the update storing it
        with the build's key. It never clears ``build_excerpt``.
    """

    def update(memory: RowMemory) -> RowMemory:
        if new is None or new.excerpt is None:
            return memory
        key = (new.build.job_path, new.build.number)
        return dataclasses.replace(memory, build_excerpt=BuildExcerpt(key, new.excerpt))

    return update


def _compose(first: MemoryUpdate | None, second: MemoryUpdate) -> MemoryUpdate:
    """Return the update applying ``first`` (when given), then ``second``."""
    if first is None:
        return second

    def update(memory: RowMemory) -> RowMemory:
        return second(first(memory))

    return update


def _ends_after(finished: FinishedBuild, cutoff: datetime) -> bool:
    """Return whether the build ended at or after ``cutoff``."""
    end = build_end(finished.build)
    return end is not None and end >= cutoff


def _last_fetched(key: IssueKey, ctx: PollContext) -> datetime | None:
    """Return when the key's repo was last read; ``None`` when unknown."""
    ref = ctx.repos.by_full_name(key[0])
    if ref is None:
        return None
    state = ctx.snapshot.repos.get(ref.name)
    return state.last_fetched if state is not None else None


def _config_mtime() -> float | None:
    """Return the mtime of config.toml; ``None`` when it cannot be read."""
    try:
        return user_config.get_config_file_path().stat().st_mtime
    except OSError:
        return None


def _issue_of(
    parsed: BuildName | None, repos: RepoRegistry
) -> tuple[IssueKey, str] | None:
    """Return the issue key and step of a parsed LABEL or display name."""
    if parsed is None:
        return None
    ref = repos.by_name(parsed.repo)
    if ref is None:
        return None
    return (ref.full_name, parsed.issue), parsed.step


def build_issue(build: BuildInfo, repos: RepoRegistry) -> tuple[IssueKey, str] | None:
    """Return the issue key and step of a build.

    Args:
        build: A build of the overview.
        repos: The repo registry; the build names the config section.

    Returns:
        ``(issue key, step)`` from the ``LABEL`` parameter, else from the
        display name; ``None`` for test builds, unnamed builds without
        ``LABEL`` and repos not in the registry.
    """
    return _issue_of(parse_build(build), repos)


def _shown_paths(ctx: PollContext) -> list[str]:
    """Return the distinct executor job paths of the shown repos, in repo order."""
    return list(
        dict.fromkeys(
            ref.executor_job_path
            for ref in ctx.repos.refs
            if ref.executor_job_path and ctx.settings.get(f"repos.{ref.name}.show")
        )
    )


def _newest(builds: Iterable[BuildInfo]) -> BuildInfo | None:
    """Return the build that started last; ``None`` for no builds."""
    return max(builds, key=lambda b: (b.timestamp, b.number), default=None)


def _last_build_update(build: BuildInfo) -> MemoryUpdate:
    """Return the memory update overwriting ``last_build`` with ``build``."""

    def update(memory: RowMemory) -> RowMemory:
        return dataclasses.replace(memory, last_build=build)

    return update


def _waiting(builds: Iterable[BuildInfo]) -> BuildInfo | None:
    """Return the oldest running build that has no display name of its own."""
    unnamed = [
        b
        for b in builds
        if b.status == "running" and is_unnamed(b.display_name, b.number)
    ]
    return min(unnamed, key=lambda b: (b.timestamp, b.number), default=None)


def _start_pairs(
    by_issue: Mapping[IssueKey, list[tuple[str, BuildInfo]]],
    queued: Mapping[IssueKey, set[str]],
) -> set[StartKey]:
    """Return the pairs of the running builds and the queue items."""
    pairs = {
        (key, step)
        for key, builds in by_issue.items()
        for step, build in builds
        if build.status == "running"
    }
    pairs.update((key, step) for key, steps in queued.items() for step in steps)
    return pairs


def _log_checked(
    by_issue: Mapping[IssueKey, list[tuple[str, BuildInfo]]],
) -> list[BuildInfo]:
    """Return each issue's newest running build (``JenkinsPart.running``).

    Only that build's tail is published, so older running builds of the issue
    are not read. A newest running build without an agent (unnamed) is skipped.
    """
    checked: list[BuildInfo] = []
    for pairs in by_issue.values():
        running = _newest(build for _, build in pairs if build.status == "running")
        if running is not None and not is_unnamed(running.display_name, running.number):
            checked.append(running)
    return checked


def _tail_of(
    running: BuildInfo | None, tails: Mapping[BuildKey, LogTail]
) -> LogTail | None:
    """Return the tail of ``running``; ``None`` without one."""
    if running is None:
        return None
    return tails.get((running.job_path, running.number))


class JenkinsSource:
    """Reads executors, queue and recent builds of the shown repos' job paths."""

    name = SOURCE_NAME
    cost: Literal["local"] = "local"
    interval = timedelta(seconds=10)
    after: tuple[str, ...] = ()

    def __init__(
        self,
        *,
        client_factory: Callable[[], JenkinsClient] = create_jenkins_client,
        config_mtime: Callable[[], float | None] = _config_mtime,
        clock: Callable[[], datetime] = utc_now,
        log_cache_factory: Callable[[], LogCache] = open_log_cache,
        capacity_reader: Callable[[], int | None] = user_config.get_executor_capacity,
        quiet_after: timedelta = QUIET_AFTER,
        timer: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client_factory = client_factory
        self._config_mtime = config_mtime
        self._clock = clock
        self._timer = timer
        self._polls = PollHistory()
        self._log_cache_factory = log_cache_factory
        self._capacity_reader = capacity_reader
        # A source never runs concurrently with itself, so no lock.
        self._loaded = False
        self._mtime: float | None = None
        self._cached: JenkinsClient | None = None
        self._capacity: int | None = None
        """Executor capacity read with the client, at the same config mtime."""
        self._previous: list[BuildInfo] | None = None
        self._previous_paths: frozenset[str] = frozenset()
        self._logs: LogCache | None = None
        self._finished: list[FinishedBuild] = []
        self._overlays: dict[IssueKey, datetime] = {}
        """Keys whose ``pending_label`` this source set, to that build's end."""
        self._seen: frozenset[StartKey] = frozenset()
        """Queued / running pairs of the previous poll."""
        self._started: frozenset[StartKey] = frozenset()
        """Pairs published as ``STARTED_BUILDS``."""
        self._growth = LogGrowth(quiet_after)
        self._job_nodes = JobNodes()
        """Kept across client rebuilds: the last known node stays."""

    def enabled(self, settings: Settings) -> bool:
        """Return ``True``; without credentials the poll reports not configured."""
        del settings
        return True

    def _client(self) -> JenkinsClient | None:
        """Return the client; rebuilt only when config.toml's mtime changed.

        The executor capacity is re-read at the same time; an invalid value
        reads as ``None``. A rebuild clears the poll history: the new client
        may talk to another server.

        Returns:
            The client, or ``None`` when Jenkins is not configured.
        """
        mtime = self._config_mtime()
        if self._loaded and mtime == self._mtime:
            return self._cached
        self._polls.clear()
        try:
            self._cached = self._client_factory()
        except ValueError:
            self._cached = None
        try:
            self._capacity = self._capacity_reader()
        except ValueError:
            self._capacity = None
        self._mtime = mtime
        self._loaded = True
        return self._cached

    def _console_log(self, client: JenkinsClient, job_path: str, number: int) -> str:
        """Return a finished build's console log; the cache opens on first use.

        Raises:
            JenkinsError: The download failed.
        """  # noqa: DOC502 - raised by the client call
        if self._logs is None:
            self._logs = self._log_cache_factory()
        return self._logs.get(job_path, number, True, client.get_console_output)

    def _read_log(
        self, client: JenkinsClient, build: BuildInfo
    ) -> tuple[str | None, LogExcerpt | None]:
        """Return the label a finished build's console log ended on, and its excerpt.

        A failed download logs one warning and is not retried.

        Returns:
            ``(label, excerpt)``: the label is ``None`` when the log changed no
            label; both are ``None`` when the log is unavailable. The
            excerpt's lines are scrubbed before warnings are cut.
        """
        try:
            text = self._console_log(client, build.job_path, build.number)
        except JenkinsError as exc:
            logger.warning(
                "Console log of %s #%d unavailable: %s",
                build.job_path,
                build.number,
                exc,
            )
            return None, None
        return read_log(text, scrub_text)

    def _new_finished(
        self,
        client: JenkinsClient,
        builds: list[BuildInfo],
        repos: RepoRegistry,
        cutoff: datetime,
    ) -> list[FinishedBuild]:
        """Return the builds of issues that finished since the previous poll.

        Builds of a job path the previous poll did not read are baseline only.
        Builds that ended before ``cutoff`` (seen only after a long outage)
        get no log download and no entry.
        """
        if self._previous is None:
            return []
        new: list[FinishedBuild] = []
        for build in changed_builds(self._previous, builds):
            if build.job_path not in self._previous_paths:
                continue
            end = build_end(build)
            if build.status in _NOT_FINISHED or end is None or end < cutoff:
                continue
            mapped = build_issue(build, repos)
            if mapped is not None:
                label, excerpt = self._read_log(client, build)
                stored = excerpt if build.status in PROBLEM_STATUSES else None
                new.append(FinishedBuild(mapped[0], build, label, stored))
        return new

    def _overlay_memory(
        self,
        ctx: PollContext,
        new: list[FinishedBuild],
        last_build: Mapping[IssueKey, MemoryUpdate],
    ) -> dict[IssueKey, MemoryUpdate]:
        """Return one memory update per key, overlays composed after ``last_build``.

        Per key: ``last_build``, then ``pending_label``, then ``build_excerpt``.
        Keys leave ``_overlays`` once their repo was read after the build end.
        """
        newest: dict[IssueKey, FinishedBuild] = {}
        for finished in new:
            best = newest.get(finished.key)
            if best is None or _newest((best.build, finished.build)) is finished.build:
                newest[finished.key] = finished
        memory = dict(last_build)
        keys = {f.key for f in self._finished} | self._overlays.keys()
        for key in keys:
            fetched = _last_fetched(key, ctx)
            memory[key] = _compose(
                _compose(
                    last_build.get(key),
                    pending_update(newest.get(key), last_fetched=fetched),
                ),
                excerpt_update(newest.get(key)),
            )
            self._drop_overlay_if_read(key, fetched)
        return memory

    def _clear_overlays(self, ctx: PollContext) -> dict[IssueKey, MemoryUpdate]:
        """Return the clearing update of every overlay key; drop the read ones."""
        memory: dict[IssueKey, MemoryUpdate] = {}
        for key in list(self._overlays):
            fetched = _last_fetched(key, ctx)
            memory[key] = pending_update(None, last_fetched=fetched)
            self._drop_overlay_if_read(key, fetched)
        return memory

    def _drop_overlay_if_read(self, key: IssueKey, fetched: datetime | None) -> None:
        """Forget the overlay of ``key`` once its repo was read after the build end."""
        end = self._overlays.get(key)
        if end is not None and fetched is not None and fetched > end:
            del self._overlays[key]

    def _update_started(self, ctx: PollContext, current: set[StartKey]) -> None:
        """Keep the listed pairs still seen; add the new ones of job paths read before.

        Must run before ``_previous_paths`` is overwritten by this poll.
        """

        def path_read_before(key: IssueKey) -> bool:
            ref = ctx.repos.by_full_name(key[0])
            return ref is not None and ref.executor_job_path in self._previous_paths

        self._started = frozenset(
            pair
            for pair in current
            if pair in self._started
            or (pair not in self._seen and path_read_before(pair[0]))
        )
        self._seen = frozenset(current)

    def poll(self, ctx: PollContext) -> SourceResult:
        """Read executors, queue and builds; map the builds to their issues.

        Any exception of a configured poll is recorded as a failed poll in the
        poll history before it propagates.

        Returns:
            ``JENKINS`` per issue with a build or a queue item, ``EXECUTORS``,
            ``FINISHED_BUILDS``, ``BUILD_LIST`` and ``STARTED_BUILDS`` as global
            facts, and per issue one memory update writing ``last_build`` and
            setting / clearing ``pending_label``. Not configured: ``EXECUTORS``
            = ``Fact(None)`` and the clearing updates of the overlays this
            source set.

        Raises:
            JenkinsError: A Jenkins request failed.
        """  # noqa: DOC502 - raised by the client calls
        client = self._client()
        now = self._clock()
        if client is None:
            self._previous = None
            self._previous_paths = frozenset()
            self._seen = frozenset()
            self._started = frozenset()
            not_configured: dict[PartKey[Any], Fact[Any]] = {EXECUTORS: Fact(None, now)}
            return SourceResult(
                global_facts=not_configured, memory=self._clear_overlays(ctx)
            )
        try:
            return self._poll_client(client, ctx, now)
        except Exception:
            self._polls.append(None)
            raise

    def _poll_client(  # pylint: disable=too-many-locals
        self, client: JenkinsClient, ctx: PollContext, now: datetime
    ) -> SourceResult:
        """Poll a configured client.

        Only ``get_executor_summary`` is timed; the time is recorded once the
        rest of the poll has succeeded.

        Returns:
            The result described in ``poll``.
        """
        started = self._timer()
        summary = client.get_executor_summary()
        summary_ms = (self._timer() - started) * 1000
        paths = _shown_paths(ctx)
        builds = client.get_builds_overview(paths, RECENT_LIMIT) if paths else []

        by_issue: dict[IssueKey, list[tuple[str, BuildInfo]]] = {}
        for build in builds:
            mapped = build_issue(build, ctx.repos)
            if mapped is not None:
                by_issue.setdefault(mapped[0], []).append((mapped[1], build))
        queued: dict[IssueKey, set[str]] = {}
        for label in summary.queued_labels:
            mapped = _issue_of(parse_build_name(label), ctx.repos)
            if mapped is not None:
                queued.setdefault(mapped[0], set()).add(mapped[1])
        tails = self._growth.update(client, _log_checked(by_issue), now)

        facts: dict[IssueKey, Fact[Any]] = {}
        memory: dict[IssueKey, MemoryUpdate] = {}
        for key in by_issue.keys() | queued.keys():
            issue_builds = by_issue.get(key, [])
            newest = _newest(build for _, build in issue_builds)
            finished: dict[str, BuildInfo] = {}
            for step, build in issue_builds:
                if build.status in _NOT_FINISHED:
                    continue
                best = finished.get(step)
                if best is None or _newest((best, build)) is build:
                    finished[step] = build
            running = _newest(
                build for _, build in issue_builds if build.status == "running"
            )
            facts[key] = Fact(
                JenkinsPart(
                    newest,
                    finished,
                    frozenset(queued.get(key, ())),
                    running,
                    log_tail=_tail_of(running, tails),
                ),
                now,
            )
            if newest is not None:
                memory[key] = _last_build_update(newest)

        cutoff = now - KEEP_FINISHED
        new = self._new_finished(client, builds, ctx.repos, cutoff)
        self._finished = [f for f in self._finished + new if _ends_after(f, cutoff)]
        for entry in new:
            end = build_end(entry.build)
            if entry.log_label and end is not None:
                self._overlays[entry.key] = max(end, self._overlays.get(entry.key, end))
        memory = self._overlay_memory(ctx, new, memory)
        self._update_started(ctx, _start_pairs(by_issue, queued))
        nodes = self._job_nodes.update(
            builds, paths, partial(self._console_log, client)
        )
        repo_nodes = tuple(
            (ref.name, nodes.get(ref.executor_job_path))
            for ref in ctx.repos.refs
            if ref.executor_job_path
        )

        self._previous = builds
        self._previous_paths = frozenset(paths)
        self._polls.append(summary_ms)
        global_facts: dict[PartKey[Any], Fact[Any]] = {
            EXECUTORS: Fact(
                JenkinsExecutors(
                    summary,
                    _waiting(builds),
                    capacity=self._capacity,
                    polls=self._polls,
                    repo_nodes=repo_nodes,
                ),
                now,
            ),
            FINISHED_BUILDS: Fact(tuple(self._finished), now),
            BUILD_LIST: Fact(BuildList(tuple(paths), tuple(builds)), now),
            STARTED_BUILDS: Fact(self._started, now),
        }
        return SourceResult(facts=facts, global_facts=global_facts, memory=memory)
