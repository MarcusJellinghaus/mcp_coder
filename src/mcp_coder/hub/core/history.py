"""Issue history: status-label changes, closed / reopened events and builds.

Pure part: entry types, ``build_history`` (pairs status-label events and
interleaves them with builds by time) and the hub's own text formatter.

Fetch part: ``load_history`` reads the GitHub events and the executor-job
builds of one issue. Each part fails on its own; its reason ends up in the
``HistoryPayload`` and the other part still shows.

Must not import ``hub.core.engine_actions`` (import cycle through the action
registry) nor ``mcp_coder.jenkins_tools`` (contract ``hub_no_jenkins_tools``).
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from mcp_coder.jenkins_operations.client import create_jenkins_client
from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.mcp_workspace_github import (
    EventData,
    IssueEventType,
    IssueIdentityMismatchError,
    IssueManager,
)
from mcp_coder.workflow_utils.rate_limit import as_rate_limit

from .footer.base import hhmm
from .model import IssueKey, RepoName
from .repos import RepoRef, RepoRegistry
from .sources.jenkins import build_issue

logger = logging.getLogger(__name__)

BUILDS_SEARCHED = 100
HISTORY_EVENT_TYPES = (
    IssueEventType.LABELED,
    IssueEventType.UNLABELED,
    IssueEventType.CLOSED,
    IssueEventType.REOPENED,
)

STATUS_PAIR_WINDOW_SECONDS = 5
STATUS_PREFIX = "status-"

_STATE_EVENTS = ("closed", "reopened")
_TIME_FORMAT = "%Y-%m-%d %H:%M"
_NONE_LABEL = "—"


@dataclass(frozen=True)
class StatusChange:
    """A status-label change; a side is ``None`` when no partner event paired."""

    at: datetime
    from_label: str | None
    to_label: str | None
    actor: str | None


@dataclass(frozen=True)
class StateChange:
    """The issue was closed or reopened (``event`` is ``closed`` / ``reopened``)."""

    at: datetime
    event: str
    actor: str | None


@dataclass(frozen=True)
class BuildEntry:
    """An executor-job build of the issue and its workflow step."""

    build: BuildInfo
    step: str


HistoryEntry = StatusChange | StateChange | BuildEntry

_TimedEvent = tuple[datetime, EventData]


def parse_event_time(created_at: str) -> datetime | None:
    """Return ``created_at`` as aware UTC; ``None`` when empty or unparseable.

    A naive time is taken as UTC.
    """
    try:
        parsed = datetime.fromisoformat(created_at)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def entry_time(entry: HistoryEntry) -> datetime:
    """Return the entry's time (a build's start time)."""
    if isinstance(entry, BuildEntry):
        return entry.build.timestamp
    return entry.at


def _status_events(timed: Sequence[_TimedEvent], event: str) -> list[_TimedEvent]:
    """Return the ``event`` events of ``status-*`` labels, in input order."""
    return [
        (at, item)
        for at, item in timed
        if item["event"] == event and (item["label"] or "").startswith(STATUS_PREFIX)
    ]


def _pair_status_events(timed: Sequence[_TimedEvent]) -> list[StatusChange]:
    """Pair unlabeled / labeled status events into ``from → to`` changes.

    Candidates lie within ``STATUS_PAIR_WINDOW_SECONDS``; same-actor pairs win,
    then the smaller gap.

    Returns:
        The paired changes, then one-sided changes for the events left over.
    """
    offs = _status_events(timed, "unlabeled")
    ons = _status_events(timed, "labeled")
    window = timedelta(seconds=STATUS_PAIR_WINDOW_SECONDS)
    candidates = sorted(
        (off[1]["actor"] != on[1]["actor"], abs(on[0] - off[0]), i, j)
        for i, off in enumerate(offs)
        for j, on in enumerate(ons)
        if abs(on[0] - off[0]) <= window
    )
    used_offs: set[int] = set()
    used_ons: set[int] = set()
    changes: list[StatusChange] = []
    for _, _, i, j in candidates:
        if i in used_offs or j in used_ons:
            continue
        used_offs.add(i)
        used_ons.add(j)
        off_event, (on_at, on_event) = offs[i][1], ons[j]
        changes.append(
            StatusChange(
                on_at,
                off_event["label"],
                on_event["label"],
                on_event["actor"] or off_event["actor"],
            )
        )
    changes.extend(
        StatusChange(at, item["label"], None, item["actor"])
        for i, (at, item) in enumerate(offs)
        if i not in used_offs
    )
    changes.extend(
        StatusChange(at, None, item["label"], item["actor"])
        for j, (at, item) in enumerate(ons)
        if j not in used_ons
    )
    return changes


def build_history(
    label_events: Sequence[EventData], builds: Sequence[BuildEntry]
) -> list[HistoryEntry]:
    """Return status changes, state changes and builds sorted by time.

    Events without a parseable time are skipped. Events are put into a
    canonical order first, so the result does not depend on input order. At
    equal times a status / state change sorts before a build.
    """
    timed: list[_TimedEvent] = []
    for item in label_events:
        at = parse_event_time(item["created_at"])
        if at is not None:
            timed.append((at, item))
    timed.sort(
        key=lambda pair: (
            pair[0],
            pair[1]["event"],
            pair[1]["label"] or "",
            pair[1]["actor"] or "",
        )
    )
    states = [
        StateChange(at, item["event"], item["actor"])
        for at, item in timed
        if item["event"] in _STATE_EVENTS
    ]
    ordered_builds = sorted(
        builds, key=lambda entry: (entry.build.timestamp, entry.build.number)
    )
    entries: list[HistoryEntry] = [
        *_pair_status_events(timed),
        *states,
        *ordered_builds,
    ]
    return sorted(
        entries, key=lambda entry: (entry_time(entry), isinstance(entry, BuildEntry))
    )


def console_url(build: BuildInfo) -> str:
    """Return the URL of the build's console page."""
    base = build.url if build.url.endswith("/") else build.url + "/"
    return base + "console"


def format_duration(ms: int) -> str:
    """Return ``"<s> s"`` under a minute, else ``"<min> min"`` (rounded down)."""
    if ms < 60_000:
        return f"{ms // 1000} s"
    return f"{ms // 60_000} min"


def _by(actor: str | None) -> str:
    """Return the ``"  by <actor>"`` suffix; empty without an actor."""
    return f"  by {actor}" if actor else ""


def entry_text(entry: HistoryEntry) -> str:
    """Return the entry as one line of text, its time in local time."""
    time = entry_time(entry).astimezone().strftime(_TIME_FORMAT)
    if isinstance(entry, StatusChange):
        return (
            f"{time}  {entry.from_label or _NONE_LABEL} → "
            f"{entry.to_label or _NONE_LABEL}{_by(entry.actor)}"
        )
    if isinstance(entry, StateChange):
        return f"{time}  issue {entry.event}{_by(entry.actor)}"
    build = entry.build
    head = f"{time}  {entry.step} #{build.number}"
    if build.status == "running":
        return f"{head}  running"
    if build.duration_ms is None:
        return f"{head}  {build.status}"
    return f"{head}  {format_duration(build.duration_ms)}  {build.status}"


@dataclass(frozen=True)
class HistoryPayload:
    """The history of one issue, with the reason for each part that failed.

    Attributes:
        entries: Status changes, state changes and builds sorted by time.
        github_error: Why the GitHub part is greyed; ``None`` when it loaded.
        jenkins_error: Why the Jenkins part is greyed; ``None`` when it loaded.
        jenkins_note: Which builds were searched; set when the Jenkins part loaded.
    """

    entries: tuple[HistoryEntry, ...]
    github_error: str | None
    jenkins_error: str | None
    jenkins_note: str | None


def rate_limit_text(until: datetime | None) -> str:
    """Return the reason shown for a rate-limited GitHub part."""
    if until is None:
        return "rate limited (reset time unknown)"
    return f"rate limited until {hhmm(until)}"


def _github_part(
    ref: RepoRef, number: int, paused_until: datetime | None
) -> tuple[list[EventData], str | None]:
    """Return the issue's label and state events, or ``[]`` and the reason.

    Makes no GitHub call while the engine is paused by a rate limit.
    """
    if paused_until is not None:
        return [], rate_limit_text(paused_until)
    try:
        manager = IssueManager(repo_url=ref.repo_url)
        events = manager.get_issue_events(number, event_types=list(HISTORY_EVENT_TYPES))
    except IssueIdentityMismatchError as exc:
        return [], str(exc)
    # Each part must fail on its own: any error greys only the GitHub part.
    except Exception as exc:  # pylint: disable=broad-exception-caught
        rate_limit = as_rate_limit(exc)
        if rate_limit is not None:
            return [], rate_limit_text(rate_limit.reset_at)
        return [], str(exc)
    return events, None


def _jenkins_part(
    ref: RepoRef, key: IssueKey, registry: RepoRegistry
) -> tuple[list[BuildEntry], str | None]:
    """Return the issue's executor-job builds, or ``[]`` and the reason.

    Searches the newest ``BUILDS_SEARCHED`` builds; a build belongs to the
    issue by its ``LABEL``, else its display name (``build_issue``).
    """
    job = ref.executor_job_path
    if not job:
        return [], f"no executor_job_path for {ref.name}"
    try:
        builds = create_jenkins_client().get_builds_overview([job], BUILDS_SEARCHED)
    # Each part must fail on its own: any error greys only the Jenkins part.
    # Neither call logs its own failure, so it is logged here.
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning("History: Jenkins builds of %s not loaded: %s", job, exc)
        return [], str(exc)
    entries = [
        BuildEntry(build, match[1])
        for build in builds
        if (match := build_issue(build, registry)) is not None and match[0] == key
    ]
    return entries, None


def load_history(
    registry: RepoRegistry,
    repo_name: RepoName,
    key: IssueKey,
    paused_until: datetime | None,
) -> HistoryPayload:
    """Load the history of one issue: at most one GitHub and one Jenkins request.

    Args:
        registry: The repo registry.
        repo_name: The config section of the issue's repo.
        key: The issue key.
        paused_until: End of the engine's rate-limit pause; while set, the
            GitHub part is skipped.

    Returns:
        The entries plus, per part, the reason it failed.
    """
    ref = registry.by_name(repo_name)
    if ref is None:
        reason = f"repo {repo_name} not configured"
        return HistoryPayload((), reason, reason, None)
    events, github_error = _github_part(ref, key[1], paused_until)
    builds, jenkins_error = _jenkins_part(ref, key, registry)
    note = (
        None
        if jenkins_error
        else (
            f"searched the newest {BUILDS_SEARCHED} builds of {ref.executor_job_path}"
        )
    )
    return HistoryPayload(
        tuple(build_history(events, builds)), github_error, jenkins_error, note
    )
