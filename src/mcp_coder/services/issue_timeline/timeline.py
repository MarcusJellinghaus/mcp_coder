"""Issue timeline model and rules.

A pure module: no I/O, no ``hub``, no Qt. Holds the timeline types, the
parsing of GitHub issue events and the pairing of unlabeled / labeled
status events into status changes.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.mcp_workspace_github import EventData

STATUS_PREFIX = "status-"
STATUS_PAIR_WINDOW_SECONDS = 5

_STATE_EVENTS = ("closed", "reopened")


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
