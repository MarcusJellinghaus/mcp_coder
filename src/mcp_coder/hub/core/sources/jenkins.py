"""``jenkins`` source: the builds of each issue and the server's executors.

Per poll: ``get_executor_summary`` first, then one ``get_builds_overview`` over
the distinct ``executor_job_path``s of the shown repos. A client error
(``JenkinsError``) propagates, so the engine marks ``JENKINS`` and
``EXECUTORS`` with the error. Without credentials ``EXECUTORS`` is
``Fact(None)``: not configured, no error. Imports only from
``jenkins_operations``, never ``jenkins_tools``.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

from mcp_coder.jenkins_operations.client import JenkinsClient, create_jenkins_client
from mcp_coder.jenkins_operations.executor import is_unnamed, parse_build_name
from mcp_coder.jenkins_operations.models import BuildInfo, ExecutorSummary
from mcp_coder.utils import user_config

from ..memory import RowMemory
from ..model import Fact, IssueKey, PartKey
from ..rate_budget import utc_now
from ..repos import RepoRegistry
from ..results import MemoryUpdate, SourceResult
from ..settings import Settings
from .base import PollContext

SOURCE_NAME = "jenkins"
RECENT_LIMIT = 50
"""Newest finished builds requested per job path."""

_NOT_FINISHED = ("running", "unknown")


@dataclass(frozen=True)
class JenkinsPart:
    """The builds of one issue in one poll."""

    newest: BuildInfo | None
    """Newest build of the issue; ``None`` while it only waits in the queue."""
    finished_by_step: Mapping[str, BuildInfo]
    """Newest finished build per step."""
    queued: frozenset[str]
    """Steps of the queue items naming the issue."""


@dataclass(frozen=True)
class JenkinsExecutors:
    """Executors and queue of the server, plus the build waiting for an agent."""

    summary: ExecutorSummary
    waiting: BuildInfo | None
    """Oldest running build still without a display name of its own."""


JENKINS: PartKey[JenkinsPart] = PartKey(SOURCE_NAME)
EXECUTORS: PartKey[JenkinsExecutors] = PartKey("executors")
"""Global fact; ``Fact(None)`` without error means Jenkins is not configured."""


def _config_mtime() -> float | None:
    """Return the mtime of config.toml; ``None`` when it cannot be read."""
    try:
        return user_config.get_config_file_path().stat().st_mtime
    except OSError:
        return None


def _issue_of(text: str, repos: RepoRegistry) -> tuple[IssueKey, str] | None:
    """Return the issue key and step named by a LABEL or display name."""
    parsed = parse_build_name(text)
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
    return _issue_of(build.label or build.display_name, repos)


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
    ) -> None:
        self._client_factory = client_factory
        self._config_mtime = config_mtime
        self._clock = clock
        # A source never runs concurrently with itself, so no lock.
        self._loaded = False
        self._mtime: float | None = None
        self._cached: JenkinsClient | None = None
        self._previous: list[BuildInfo] | None = None
        self._previous_paths: frozenset[str] = frozenset()

    def enabled(self, settings: Settings) -> bool:
        """Return ``True``; without credentials the poll reports not configured."""
        del settings
        return True

    def _client(self) -> JenkinsClient | None:
        """Return the client; rebuilt only when config.toml's mtime changed.

        Returns:
            The client, or ``None`` when Jenkins is not configured.
        """
        mtime = self._config_mtime()
        if self._loaded and mtime == self._mtime:
            return self._cached
        try:
            self._cached = self._client_factory()
        except ValueError:
            self._cached = None
        self._mtime = mtime
        self._loaded = True
        return self._cached

    def poll(self, ctx: PollContext) -> SourceResult:  # pylint: disable=too-many-locals
        """Read executors, queue and builds; map the builds to their issues.

        Returns:
            ``JENKINS`` per issue with a build or a queue item, ``EXECUTORS``
            as global fact and a ``last_build`` memory update per issue with a
            build. Not configured: only ``EXECUTORS`` = ``Fact(None)``.

        Raises:
            JenkinsError: A Jenkins request failed.
        """  # noqa: DOC502 - raised by the client calls
        client = self._client()
        now = self._clock()
        if client is None:
            self._previous = None
            self._previous_paths = frozenset()
            not_configured: dict[PartKey[Any], Fact[Any]] = {EXECUTORS: Fact(None, now)}
            return SourceResult(global_facts=not_configured)
        summary = client.get_executor_summary()
        paths = _shown_paths(ctx)
        builds = client.get_builds_overview(paths, RECENT_LIMIT) if paths else []

        by_issue: dict[IssueKey, list[tuple[str, BuildInfo]]] = {}
        for build in builds:
            mapped = build_issue(build, ctx.repos)
            if mapped is not None:
                by_issue.setdefault(mapped[0], []).append((mapped[1], build))
        queued: dict[IssueKey, set[str]] = {}
        for label in summary.queued_labels:
            mapped = _issue_of(label, ctx.repos)
            if mapped is not None:
                queued.setdefault(mapped[0], set()).add(mapped[1])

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
            facts[key] = Fact(
                JenkinsPart(newest, finished, frozenset(queued.get(key, ()))), now
            )
            if newest is not None:
                memory[key] = _last_build_update(newest)

        self._previous = builds
        self._previous_paths = frozenset(paths)
        global_facts: dict[PartKey[Any], Fact[Any]] = {
            EXECUTORS: Fact(JenkinsExecutors(summary, _waiting(builds)), now)
        }
        return SourceResult(facts=facts, global_facts=global_facts, memory=memory)
