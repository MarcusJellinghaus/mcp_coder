"""Issue timeline model and rules.

A pure module: no network I/O, no ``hub``, no Qt. Holds the timeline types,
the parsing of GitHub issue events, the pairing of unlabeled / labeled status
events into status changes, and ``build_timeline``, which turns those changes
and the issue's builds into periods with roles, durations and child builds.
The only file read is the bundled ``labels.json``, cached in-process.
"""

from __future__ import annotations

import functools
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Literal

from mcp_coder.config.label_config import get_labels_config_path, load_labels_config
from mcp_coder.config.workflow_mapping import BUSY_OF_STEP
from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.mcp_workspace_github import EventData

STATUS_PREFIX = "status-"
STATUS_PAIR_WINDOW_SECONDS = 5

BUILD_START_TOLERANCE = timedelta(minutes=2)
"""Dispatch starts the build before it writes the bot_busy label (coordinator dispatch_workflow)."""

_STATE_EVENTS = ("closed", "reopened")

Role = Literal["coordinator", "bot", "human"]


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


@dataclass(frozen=True)
class Period:
    """One row with Phase and Who: a status period, a reopen, or a change without duration.

    Attributes:
        start: Start time, aware UTC.
        label: Status label of the period; ``None`` after a one-sided removal.
        from_label: Status label before the change.
        role: Who made the transition, derived from the labels.
        actor: GitHub login of the event's actor.
        duration: ``None`` for a change while closed or a one-sided removal.
        current: The period runs until the load time (``now``).
        reopened: Started by a reopen, not by a status change.
        builds: Builds that ran in this ``bot_busy`` period, by start time.
        bot_build: For a bot transition, the newest build of the busy period
            it ends.
    """

    start: datetime
    label: str | None
    from_label: str | None
    role: Role
    actor: str | None
    duration: timedelta | None
    current: bool = False
    reopened: bool = False
    builds: tuple[BuildEntry, ...] = ()
    bot_build: BuildEntry | None = None


TimelineRow = Period | StateChange | BuildEntry


@dataclass(frozen=True)
class IssueTimeline:
    """The timeline of one issue at load time, with the reason for each part that failed.

    Attributes:
        rows: Timeline rows sorted by time (``build_timeline``).
        now: Load time; the current period's duration is "as of" this.
        github_error: Why the GitHub part is missing; ``None`` when it loaded.
        jenkins_error: Why the Jenkins part is missing; ``None`` when it loaded.
        jenkins_note: Which builds were searched and which were not loaded; set
            when the Jenkins part loaded.
    """

    rows: tuple[TimelineRow, ...]
    now: datetime
    github_error: str | None
    jenkins_error: str | None
    jenkins_note: str | None


@functools.cache
def _categories() -> dict[str, str]:
    """Read the categories of the bundled labels.json.

    Returns:
        Status label name -> category, for the labels that have one.
    """
    config = load_labels_config(get_labels_config_path())
    return {
        item["name"]: item["category"]
        for item in config["workflow_labels"]
        if "category" in item
    }


def label_category(label: str | None) -> str | None:
    """Return the ``labels.json`` category of ``label``; ``None`` when unknown."""
    if label is None:
        return None
    return _categories().get(label)


def _role(from_label: str | None, to_label: str | None) -> Role:
    """Return who makes the transition ``from_label -> to_label``."""
    from_category = label_category(from_label)
    if from_category == "bot_pickup" and label_category(to_label) == "bot_busy":
        return "coordinator"
    if from_category == "bot_busy":
        return "bot"
    return "human"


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


def changes_from_events(
    events: Sequence[EventData],
) -> list[StatusChange | StateChange]:
    """Return the status and state changes of ``events``, sorted by time.

    Events without a parseable time are skipped and non-status labels are
    ignored. Events are put into a canonical order first, so the result does
    not depend on input order. At equal times a close / reopen sorts before a
    status change.
    """
    timed: list[_TimedEvent] = []
    for item in events:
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
    changes: list[StatusChange | StateChange] = [*_pair_status_events(timed), *states]
    return sorted(
        changes, key=lambda change: (change.at, isinstance(change, StatusChange))
    )


_PeriodRows = list[Period | StateChange]


def _period_rows(
    changes: Sequence[StatusChange | StateChange], now: datetime
) -> tuple[_PeriodRows, dict[int, int]]:
    """Turn sorted changes into period and close rows.

    Returns:
        The rows in change order, and for each period started by a transition
        out of a running period, row index -> row index of the period it ended.
    """
    rows: _PeriodRows = []
    ended_by: dict[int, int] = {}
    is_open = True
    label: str | None = None
    running: int | None = None

    def end(at: datetime, current: bool = False) -> int | None:
        """End the running period at ``at``.

        Returns:
            The row index of the ended period; ``None`` when none was running.
        """
        nonlocal running
        index, running = running, None
        if index is not None:
            period = rows[index]
            if isinstance(period, Period):
                rows[index] = replace(
                    period, duration=at - period.start, current=current
                )
        return index

    for change in changes:
        if isinstance(change, StateChange):
            end(change.at)
            if change.event == "reopened":
                is_open = True
                rows.append(
                    Period(
                        change.at,
                        label,
                        label,
                        "human",
                        change.actor,
                        None,
                        reopened=True,
                    )
                )
                running = len(rows) - 1
            else:
                is_open = False
                rows.append(change)
            continue
        from_label = change.from_label or label
        label = change.to_label
        period = Period(
            change.at,
            change.to_label,
            from_label,
            _role(from_label, change.to_label),
            change.actor,
            None,
        )
        if not is_open:
            rows.append(period)
            continue
        previous = end(change.at)
        rows.append(period)
        if previous is not None:
            ended_by[len(rows) - 1] = previous
        if change.to_label:
            running = len(rows) - 1
    end(now, current=True)
    return rows, ended_by


def _build_key(entry: BuildEntry) -> tuple[datetime, int]:
    return entry.build.timestamp, entry.build.number


def _hit_rank(
    busy_label: str | None, hit: tuple[int, datetime, str | None]
) -> tuple[bool, datetime]:
    return hit[2] == busy_label, hit[1]


def _attach_builds(
    rows: _PeriodRows, builds: Sequence[BuildEntry]
) -> tuple[dict[int, list[BuildEntry]], list[BuildEntry]]:
    """Assign each build to the ``bot_busy`` period it ran in.

    A period's window is ``[start - BUILD_START_TOLERANCE, end)``. Among
    several matching periods the one labelled ``BUSY_OF_STEP[step]`` wins,
    then the latest-starting one.

    Returns:
        Row index -> builds of that period, and the builds matching no period.
    """
    busy = [
        (index, row.start, row.start + row.duration, row.label)
        for index, row in enumerate(rows)
        if isinstance(row, Period)
        and row.duration is not None
        and label_category(row.label) == "bot_busy"
    ]
    children: dict[int, list[BuildEntry]] = {}
    top_level: list[BuildEntry] = []
    for entry in builds:
        at = entry.build.timestamp
        hits = [
            (index, start, label)
            for index, start, end, label in busy
            if start - BUILD_START_TOLERANCE <= at < end
        ]
        if not hits:
            top_level.append(entry)
            continue
        busy_label = BUSY_OF_STEP.get(entry.step)
        best = max(hits, key=functools.partial(_hit_rank, busy_label))
        children.setdefault(best[0], []).append(entry)
    return children, top_level


def _row_time(row: TimelineRow) -> datetime:
    if isinstance(row, Period):
        return row.start
    if isinstance(row, StateChange):
        return row.at
    return row.build.timestamp


def build_timeline(
    changes: Sequence[StatusChange | StateChange],
    builds: Sequence[BuildEntry],
    now: datetime,
) -> tuple[TimelineRow, ...]:
    """Return the timeline rows of an issue, sorted by time.

    Args:
        changes: Status and state changes, sorted as ``changes_from_events``
            returns them.
        builds: The issue's executor builds.
        now: Load time; the last running period lasts until it.

    Returns:
        Periods (with their builds as children), close rows and the builds
        outside every ``bot_busy`` period. At equal times a period or close
        sorts before a build.
    """
    rows, ended_by = _period_rows(changes, now)
    children, top_level = _attach_builds(rows, builds)
    for index, entries in children.items():
        period = rows[index]
        if isinstance(period, Period):
            rows[index] = replace(period, builds=tuple(sorted(entries, key=_build_key)))
    for index, ended in ended_by.items():
        period = rows[index]
        if isinstance(period, Period) and period.role == "bot" and children.get(ended):
            newest = max(children[ended], key=_build_key)
            rows[index] = replace(period, bot_build=newest)
    timeline: list[TimelineRow] = [*rows, *top_level]
    return tuple(
        sorted(timeline, key=lambda row: (_row_time(row), isinstance(row, BuildEntry)))
    )
