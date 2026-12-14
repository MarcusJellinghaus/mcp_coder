"""Issue timeline model and rules.

A pure module: no network I/O, no ``hub``, no Qt. Holds the timeline types,
the parsing of GitHub issue events, the pairing of unlabeled / labeled status
events into status changes, and ``build_timeline``, which turns those changes,
the issue's builds and its comments into periods with roles, durations, child
builds and child comments, and merges in the opened / merged / closed events of
the issue's closing PRs. A workflow failure comment goes under the build its
``Build`` field names; other comments go into the period they were written in.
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
from mcp_coder.jenkins_operations.diagnostics import job_path_from_build_url
from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.mcp_workspace_github import CommentData, EventData
from mcp_coder.workflow_utils.failure_handling import (
    FailureComment,
    parse_failure_comment,
)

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
class CommentEntry:
    """An issue comment; ``failure`` is set only for a trusted workflow comment.

    Attributes:
        at: ``created_at`` as aware UTC; ``None`` when missing or unparseable.
        author: GitHub login of the author.
        body: Raw body; renderers decide what to show.
        url: The comment on GitHub.
        trusted: The author is a trusted commenter.
        failure: The parsed workflow failure / hand-off / crash comment.
    """

    at: datetime | None
    author: str | None
    body: str
    url: str
    trusted: bool
    failure: FailureComment | None = None


@dataclass(frozen=True)
class BuildEntry:
    """An executor-job build of the issue, its workflow step and its comments."""

    build: BuildInfo
    step: str
    comments: tuple[CommentEntry, ...] = ()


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
        comments: Comments written in this period and not under a build, in
            input order.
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
    comments: tuple[CommentEntry, ...] = ()


PrEventKind = Literal["opened", "merged", "closed"]


@dataclass(frozen=True)
class PrEvent:
    """A closing PR of the issue was opened, merged or closed (top-level row, no duration).

    Attributes:
        at: Time of the event, aware UTC.
        kind: ``opened``, ``merged`` or ``closed``.
        ref: ``#N``, or ``owner/repo#N`` for a PR in another repo.
        author: PR author's login; ``""`` for a deleted user.
        url: The PR's page on GitHub.
        role: ``bot`` when ``at`` lies in a ``bot_busy`` period (set by ``build_timeline``).
    """

    at: datetime
    kind: PrEventKind
    ref: str
    author: str
    url: str
    role: Role = "human"


TimelineRow = Period | StateChange | PrEvent | BuildEntry | CommentEntry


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
        comments_error: Why the comments part is missing; ``None`` when it
            loaded.
        pr_error: Why the PR part is missing; ``None`` when it loaded or found nothing.
        github_not_found: GitHub answered 404 / 410 for the issue.
    """

    rows: tuple[TimelineRow, ...]
    now: datetime
    github_error: str | None
    jenkins_error: str | None
    jenkins_note: str | None
    comments_error: str | None = None
    pr_error: str | None = None
    github_not_found: bool = False

    def part_errors(self) -> dict[str, str | None]:
        """Return each part's failure reason; ``None`` for a part that loaded.

        A new timeline part adds its ``*_error`` field here.
        """
        return {
            "github": self.github_error,
            "jenkins": self.jenkins_error,
            "comments": self.comments_error,
            "pr": self.pr_error,
        }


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


def comment_entry(data: CommentData, trusted: bool) -> CommentEntry:
    """Return the timeline entry of an issue comment.

    The body is parsed as a workflow failure comment only when ``trusted``,
    so an untrusted look-alike is never linked to a build.

    Args:
        data: The comment as GitHub returns it.
        trusted: The author is a trusted commenter.

    Returns:
        The entry; ``at`` is ``None`` when ``created_at`` is missing or
        unparseable.
    """
    return CommentEntry(
        at=parse_event_time(data["created_at"] or ""),
        author=data["user"],
        body=data["body"],
        url=data["url"],
        trusted=trusted,
        failure=parse_failure_comment(data["body"]) if trusted else None,
    )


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


_BuildRef = tuple[str, int]


def _build_ref(url: str) -> _BuildRef | None:
    """Return ``(job path, build number)`` of a Jenkins build URL.

    Scheme and host are ignored, as in ``job_path_from_build_url``.

    Returns:
        ``None`` for a job URL or a build URL without a number (``lastBuild``).
    """
    job_path = job_path_from_build_url(url)
    # ".../job/Executor/5" -> [..., "Executor", "5"]; a job URL such as
    # ".../job/5" has "job" before its last segment.
    parts = url.rstrip("/").rsplit("/", 2)
    if job_path is None or len(parts) < 3 or parts[1] == "job":
        return None
    if not parts[2].isdigit():
        return None
    return job_path, int(parts[2])


def _attach_comments_to_builds(
    builds: Sequence[BuildEntry], comments: Sequence[CommentEntry]
) -> tuple[list[BuildEntry], list[CommentEntry]]:
    """Put each workflow comment under the build its ``Build`` field names.

    Returns:
        The builds carrying their comments, and the comments matching no build.
    """
    by_ref: dict[_BuildRef, list[CommentEntry]] = {
        (entry.build.job_path, entry.build.number): [] for entry in builds
    }
    loose: list[CommentEntry] = []
    for comment in comments:
        url = comment.failure.build_url if comment.failure else None
        ref = _build_ref(url) if url else None
        if ref is not None and ref in by_ref:
            by_ref[ref].append(comment)
        else:
            loose.append(comment)
    attached: list[BuildEntry] = []
    for entry in builds:
        matched = by_ref.pop((entry.build.job_path, entry.build.number), [])
        attached.append(
            replace(entry, comments=(*entry.comments, *matched)) if matched else entry
        )
    return attached, loose


def _period_index(rows: _PeriodRows, at: datetime | None) -> int | None:
    """Return the row index of the period running at ``at``.

    A period's window is ``[start, start + duration)``; the current period's
    ends at ``now``, so a comment after ``now`` matches nothing. Periods
    without a duration match nothing.
    """
    if at is None:
        return None
    for index, row in enumerate(rows):
        if not isinstance(row, Period) or row.duration is None:
            continue
        if row.start <= at < row.start + row.duration:
            return index
    return None


def _attach_comments_to_periods(
    rows: _PeriodRows, comments: Sequence[CommentEntry]
) -> tuple[dict[int, list[CommentEntry]], list[CommentEntry]]:
    """Assign each comment to the period it was written in (``_period_index``).

    Returns:
        Row index -> comments of that period, and the comments matching no
        period.
    """
    children: dict[int, list[CommentEntry]] = {}
    top_level: list[CommentEntry] = []
    for comment in comments:
        index = _period_index(rows, comment.at)
        if index is None:
            top_level.append(comment)
        else:
            children.setdefault(index, []).append(comment)
    return children, top_level


def _in_bot_busy(rows: _PeriodRows, at: datetime) -> bool:
    """Return whether ``at`` lies in a ``bot_busy`` period, its end included."""
    return any(
        isinstance(row, Period)
        and row.duration is not None
        and label_category(row.label) == "bot_busy"
        and row.start <= at <= row.start + row.duration
        for row in rows
    )


def _row_time(row: TimelineRow) -> datetime | None:
    if isinstance(row, Period):
        return row.start
    if isinstance(row, (StateChange, PrEvent, CommentEntry)):
        return row.at
    return row.build.timestamp


_MIN_TIME = datetime.min.replace(tzinfo=UTC)


def row_sort_key(row: TimelineRow) -> tuple[bool, datetime, int]:
    """Return the sort key of a timeline row.

    Rows without a time sort last. At equal times a period or close sorts
    first, then a PR row, then a build, then a comment.
    """
    at = _row_time(row)
    if isinstance(row, CommentEntry):
        rank = 3
    elif isinstance(row, BuildEntry):
        rank = 2
    elif isinstance(row, PrEvent):
        rank = 1
    else:
        rank = 0
    return at is None, at or _MIN_TIME, rank


def build_timeline(
    changes: Sequence[StatusChange | StateChange],
    builds: Sequence[BuildEntry],
    now: datetime,
    *,
    comments: Sequence[CommentEntry] = (),
    prs: Sequence[PrEvent] = (),
) -> tuple[TimelineRow, ...]:
    """Return the timeline rows of an issue, sorted by ``row_sort_key``.

    A trusted workflow comment whose ``Build`` URL names a loaded build (same
    job path and number; host ignored) goes under that build, whatever its
    time. Every other comment goes into the period it was written in, else to
    the top level. Comments under a build or period keep input order.

    Args:
        changes: Status and state changes, sorted as ``changes_from_events``
            returns them.
        builds: The issue's executor builds.
        now: Load time; the last running period lasts until it.
        comments: The issue's comments, in GitHub's (chronological) order.
        prs: Events of the issue's closing PRs; their ``role`` is replaced.

    Returns:
        Periods (with their builds and comments as children), close rows, PR
        rows, the builds outside every ``bot_busy`` period and the comments
        outside every build and period. Rows without a time come last. A PR
        row is always top-level; its role is ``bot`` when its time lies in a
        ``bot_busy`` period, end included, else ``human`` (never taken from the
        PR author: the workflow opens PRs with the user's token).
    """
    rows, ended_by = _period_rows(changes, now)
    with_comments, loose = _attach_comments_to_builds(builds, comments)
    children, top_level = _attach_builds(rows, with_comments)
    period_comments, top_comments = _attach_comments_to_periods(rows, loose)
    for index, entries in children.items():
        period = rows[index]
        if isinstance(period, Period):
            rows[index] = replace(period, builds=tuple(sorted(entries, key=_build_key)))
    for index, notes in period_comments.items():
        period = rows[index]
        if isinstance(period, Period):
            rows[index] = replace(period, comments=tuple(notes))
    for index, ended in ended_by.items():
        period = rows[index]
        if isinstance(period, Period) and period.role == "bot" and children.get(ended):
            newest = max(children[ended], key=_build_key)
            rows[index] = replace(period, bot_build=newest)
    pr_rows = [
        replace(pr, role="bot" if _in_bot_busy(rows, pr.at) else "human") for pr in prs
    ]
    timeline: list[TimelineRow] = [*rows, *pr_rows, *top_level, *top_comments]
    return tuple(sorted(timeline, key=row_sort_key))
