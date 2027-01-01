"""What a watch remembers between steps and how one step collects its output."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from mcp_coder.jenkins_operations.builds import build_end
from mcp_coder.jenkins_operations.models import BuildInfo

from ..model import HubSnapshot, IssueKey
from ..repos import RepoName
from ..sources.jenkins import BUILD_LIST, EXECUTORS
from ..sources.jenkins import SOURCE_NAME as JENKINS_SOURCE
from .builds import BuildKey
from .lines import stamped
from .options import LISTING_FRESH, Entry
from .since import Finding

JenkinsState = Literal["good", "failed"]


@dataclass(frozen=True)
class StepOutput:
    """What one step prints and whether the watch ends."""

    lines: tuple[str, ...] = ()
    """Stdout lines, in order."""
    errors: tuple[str, ...] = ()
    """Stderr lines (e.g. ``owner/repo#77: not in the issue cache``)."""
    exit_code: int | None = None
    """Set when the watch ends."""
    keys: frozenset[IssueKey] | None = None
    """New watched keys for ``scope.set_keys`` (epic mode)."""


@dataclass
class EntryState:
    """What the watch remembers of one entry."""

    printed: tuple[str, ...] | None = None
    """Status labels of the last ``label:`` line; ``None`` before the first."""
    empty_reads: int = 0
    """Consecutive reads without a status label."""
    first_seen: datetime | None = None
    """When ``printed`` was first seen."""
    decide: bool = False
    """A read awaits its label result (decided once no build of the row runs)."""
    cache_checked: bool = False
    """The not-in-cache check ran on a successful read of the entry's repo."""
    waiting: str | None = None
    """Cause (``waiting_cause``) of the last ``waiting:`` line while the rule still fires."""
    logged: str | None = None
    """Label the last log-scan ``  label:`` line announced; cleared by the next label change read."""
    wait_from: datetime | None = None
    """Wait start of the last ``waiting:`` check; only ever raised (``wait_start``)."""


@dataclass
class WatchState:  # pylint: disable=too-many-instance-attributes
    """The watch's mutable state between steps."""

    started: bool = False
    started_at: datetime | None = None
    statuses: dict[BuildKey, str] | None = None
    """Last printed status per watched build; ``None`` before the first listing."""
    seen: set[BuildKey] = field(default_factory=set)
    """Finished builds already reported."""
    jenkins_error_since: datetime | None = None
    github_errors: dict[str, str | None] = field(default_factory=dict)
    repo_errors: dict[RepoName, str | None] = field(default_factory=dict)
    fetched: dict[RepoName, datetime | None] = field(default_factory=dict)
    listed_at: datetime | None = None
    old_list_since: datetime | None = None
    """First step that saw the build list old; ``None`` while it is fresh."""
    old_list_said: bool = False
    """The ``Jenkins build list is old`` line was printed."""
    idle_anchor: datetime | None = None
    entries: dict[IssueKey, EntryState] = field(default_factory=dict)
    label_keys: set[IssueKey] = field(default_factory=set)
    """Mode ``all``: issues whose cached GitHub label is checked for a failure label."""
    findings: list[Finding] = field(default_factory=list)
    """``--since`` findings, printed right before the start result."""


class Out:
    """Collects one step's lines."""

    def __init__(self, now: datetime) -> None:
        self.now = now
        self.lines: list[str] = []
        self.errors: list[str] = []
        self.keys: frozenset[IssueKey] | None = None

    def say(self, text: str) -> None:
        """Add a time-stamped stdout line."""
        self.lines.append(stamped(self.now, text))

    def done(self, exit_code: int | None = None) -> StepOutput:
        """Return the collected output."""
        return StepOutput(tuple(self.lines), tuple(self.errors), exit_code, self.keys)


def display_name(entry: Entry) -> str:
    """Return the entry's name for stderr lines; ``owner/repo#N`` when unnamed."""
    return entry.name or f"{entry.key[0]}#{entry.key[1]}"


def jenkins_state(snapshot: HubSnapshot) -> tuple[JenkinsState | None, str | None]:
    """Return whether the snapshot's Jenkins read is good or failed, and the error.

    A failed first poll publishes no ``EXECUTORS`` fact; the source's
    ``last_error`` then marks the failure. ``EXECUTORS`` = ``Fact(None)``
    (not configured) is neither.
    """
    fact = snapshot.global_facts.get(EXECUTORS)
    source = snapshot.sources.get(JENKINS_SOURCE)
    error = source.last_error if source is not None else None
    if fact is not None and fact.error is not None:
        return "failed", error or fact.error
    if fact is not None and fact.value is not None:
        return "good", None
    if fact is None and error is not None:
        return "failed", error
    return None, None


def listing_fresh(snapshot: HubSnapshot, now: datetime) -> bool:
    """Return whether Jenkins is good and ``BUILD_LIST`` was fetched within ``LISTING_FRESH``."""
    jenkins, _ = jenkins_state(snapshot)
    fact = snapshot.global_facts.get(BUILD_LIST)
    return (
        jenkins == "good"
        and fact is not None
        and fact.error is None
        and fact.fetched_at is not None
        and now - fact.fetched_at <= LISTING_FRESH
    )


def any_running(builds: Iterable[BuildInfo]) -> bool:
    """Return whether one of the builds runs."""
    return any(build.status == "running" for build in builds)


def wait_start(
    previous: datetime | None, first_seen: datetime | None, builds: Iterable[BuildInfo]
) -> datetime | None:
    """Return the wait start: the latest of ``previous``, ``first_seen`` and a build end.

    ``previous`` is the stored wait start, ``first_seen`` the label's first
    sighting, the build ends those of the entry's finished builds; a running
    build or one without a duration has none. ``previous`` keeps the start
    from moving back when the entry's last build drops out of the build list
    (``RECENT_LIMIT`` newest builds per job path).
    """
    ends = [build_end(b) for b in builds if b.status != "running"]
    return max(
        (t for t in (previous, first_seen, *ends) if t is not None), default=None
    )


def newest(builds: Iterable[BuildInfo]) -> BuildInfo | None:
    """Return the build that started last; ``None`` for no builds."""
    return max(builds, key=lambda b: (b.timestamp, b.number), default=None)
