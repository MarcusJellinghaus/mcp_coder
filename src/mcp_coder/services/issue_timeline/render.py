"""Issue timeline renderers: table rows for the hub dialog, plain text and JSON.

The table and text renderers share one cell formatter, ``row_cells``, and one
note builder, ``notes``; they show times in local time. The JSON renderer,
``timeline_json``, writes every field with times in UTC. No Qt and no ``hub``
imports.

The table shows every comment body, for a human to read. The text and JSON
renderers withhold the bodies of untrusted comments (``comment_body``), so no
untrusted text reaches a copied or exported timeline.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.workflow_utils.failure_handling import FailureComment

from .timeline import (
    BuildEntry,
    CommentEntry,
    IssueTimeline,
    Period,
    PrEvent,
    StateChange,
    TimelineRow,
    label_category,
    row_sort_key,
)

COLUMNS = ("Start", "Duration", "Phase", "Who", "Details")
PHASE_OF_CATEGORY = {
    "bot_pickup": "waiting for coordinator",
    "bot_busy": "bot working",
    "human_action": "waiting for human",
}
NO_VALUE = "—"
TOOLTIP_LINES = 10
NO_COMMENTS_NOTE = "no comments (a failed request also shows as none — see the log)"

_TIME_FORMAT = "%Y-%m-%d %H:%M"

Cells = tuple[str, str, str, str, str]


@dataclass(frozen=True)
class TableRow:
    """One row of the timeline table, with its child rows.

    Attributes:
        cells: The texts of ``COLUMNS``.
        tooltip: Plain text: full label names, a build's console URL, a PR's
            page, or the first ``TOOLTIP_LINES`` lines of a comment's body.
        url: Console page of a build row, the PR page of a PR row, the comment
            on GitHub of a comment row; ``None`` for other rows.
        children: A period's builds and comments, merged by time; a build's
            comments. Comment and PR rows have none.
        build: ``(job_path, number)`` of a build row; set on build rows only.
            Other rows may carry a ``url`` too, so the URL does not mark a
            build row.
    """

    cells: Cells
    tooltip: str
    url: str | None
    children: tuple[TableRow, ...] = ()
    build: tuple[str, int] | None = None


def format_duration(delta: timedelta) -> str:
    """Return ``delta`` in its two largest units, rounded down.

    ``"42 s"`` under a minute, ``"5 min"`` under an hour, ``"2 h 5 min"``
    under a day, else ``"3 d 4 h"``.
    """
    seconds = int(delta.total_seconds())
    if seconds < 60:
        return f"{seconds} s"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} min"
    hours, minutes = divmod(minutes, 60)
    if hours < 24:
        return f"{hours} h {minutes} min"
    days, hours = divmod(hours, 24)
    return f"{days} d {hours} h"


def console_url(build: BuildInfo) -> str:
    """Return the URL of the build's console page."""
    base = build.url if build.url.endswith("/") else build.url + "/"
    return base + "console"


def _local(at: datetime) -> str:
    return at.astimezone().strftime(_TIME_FORMAT)


def _period_duration(period: Period, now: datetime) -> str:
    if period.duration is None:
        return ""
    text = format_duration(period.duration)
    if period.current:
        return f"{text} (as of {now.astimezone():%H:%M})"
    return text


def _period_who(period: Period) -> str:
    if period.role == "coordinator":
        return "coordinator"
    if period.role == "bot":
        if period.bot_build is None:
            return "bot"
        return f"bot · {period.bot_build.step} #{period.bot_build.build.number}"
    return _human_who(period.actor)


def _human_who(actor: str | None) -> str:
    """Return the Who text of a human transition: the role, then the actor."""
    return f"human · {actor}" if actor else "human"


def _pr_who(row: PrEvent) -> str:
    """Return the Who text of a PR row; only ``opened`` names the author.

    The PR author is not the one who merged or closed it, and the lookup does
    not return who did.
    """
    if row.role == "bot":
        return "bot"
    if row.kind == "opened":
        return _human_who(row.author or None)
    return "human"


def _period_details(period: Period) -> str:
    if period.reopened:
        return f"issue reopened ({period.label or NO_VALUE})"
    if period.label is None:
        return f"{period.from_label or NO_VALUE} removed"
    text = f"{period.from_label or NO_VALUE} → {period.label}"
    if period.duration is None:
        # A status change with a label but no duration happened while closed.
        return f"{text} (issue closed)"
    return text


def _build_duration(build: BuildInfo) -> str:
    if build.status == "running":
        return "running"
    if build.duration_ms is None:
        return ""
    return format_duration(timedelta(milliseconds=build.duration_ms))


def comment_body(comment: CommentEntry) -> str:
    """Return the body of a trusted comment, else a withheld marker.

    Returns:
        ``comment.body``, or ``[untrusted @<login>] body withheld``
        (``ghost`` when the author is unknown).
    """
    if comment.trusted:
        return comment.body
    return f"[untrusted @{comment.author or 'ghost'}] body withheld"


def _first_line(text: str) -> str:
    """Return the first non-blank line of ``text``, stripped; ``""`` if none."""
    return next((line.strip() for line in text.splitlines() if line.strip()), "")


def _comment_details(comment: CommentEntry, withhold: bool) -> str:
    failure = comment.failure
    if failure is not None:
        text = f"❌ {failure.title} {failure.kind}"
        detail = failure.error or failure.reason
        return f"{text}: {detail}" if detail else text
    return _first_line(comment_body(comment) if withhold else comment.body)


def row_cells(row: TimelineRow, now: datetime, *, withhold: bool = False) -> Cells:
    """Return the ``COLUMNS`` texts of ``row``.

    Args:
        row: A timeline row.
        now: Load time; the current period's duration is shown "as of" it.
        withhold: Show an untrusted comment's Details as ``comment_body``
            does instead of its first line.

    Returns:
        Start (local time), Duration, Phase, Who and Details.
    """
    if isinstance(row, Period):
        return (
            _local(row.start),
            _period_duration(row, now),
            PHASE_OF_CATEGORY.get(label_category(row.label) or "", NO_VALUE),
            _period_who(row),
            _period_details(row),
        )
    if isinstance(row, StateChange):
        # Close / reopen are human transitions, as the reopen period's role.
        return (_local(row.at), "", "", _human_who(row.actor), f"issue {row.event}")
    if isinstance(row, CommentEntry):
        who = "bot" if row.failure else _human_who(row.author)
        start = _local(row.at) if row.at else ""
        return (start, "", "", who, _comment_details(row, withhold))
    if isinstance(row, PrEvent):
        return (_local(row.at), "", "", _pr_who(row), f"PR {row.ref} {row.kind}")
    build = row.build
    return (
        _local(build.timestamp),
        _build_duration(build),
        "",
        "",
        f"{row.step} #{build.number}  {build.status}",
    )


def _has_comments(rows: Sequence[TimelineRow]) -> bool:
    """Return whether any comment is in ``rows``, at any depth."""
    for row in rows:
        if isinstance(row, CommentEntry):
            return True
        if isinstance(row, BuildEntry) and row.comments:
            return True
        if isinstance(row, Period) and (
            row.comments or any(entry.comments for entry in row.builds)
        ):
            return True
    return False


def notes(timeline: IssueTimeline) -> list[str]:
    """Return the note lines of ``timeline``: part errors and notes, no history.

    The Jenkins note is only shown when the Jenkins part loaded.
    ``NO_COMMENTS_NOTE`` is only shown when the events part loaded, the
    comments part did not fail and the tree holds no comment.
    """
    lines: list[str] = []
    if timeline.github_error:
        lines.append(f"GitHub: {timeline.github_error}")
    if timeline.jenkins_error:
        lines.append(f"Jenkins: {timeline.jenkins_error}")
    elif timeline.jenkins_note:
        lines.append(timeline.jenkins_note)
    if timeline.comments_error:
        lines.append(f"Comments: {timeline.comments_error}")
    elif not timeline.github_error and not _has_comments(timeline.rows):
        lines.append(NO_COMMENTS_NOTE)
    if timeline.pr_error:
        lines.append(f"PRs: {timeline.pr_error}")
    if not (
        timeline.rows
        or timeline.github_error
        or timeline.jenkins_error
        or timeline.comments_error
        or timeline.pr_error
    ):
        lines.append("no history")
    return lines


def _comment_row(comment: CommentEntry, now: datetime) -> TableRow:
    tooltip = "\n".join(comment.body.splitlines()[:TOOLTIP_LINES])
    return TableRow(row_cells(comment, now), tooltip, comment.url)


def _build_row(entry: BuildEntry, now: datetime) -> TableRow:
    url = console_url(entry.build)
    children = tuple(_comment_row(comment, now) for comment in entry.comments)
    build = (entry.build.job_path, entry.build.number)
    return TableRow(row_cells(entry, now), url, url, children, build)


def _child_row(row: BuildEntry | CommentEntry, now: datetime) -> TableRow:
    if isinstance(row, BuildEntry):
        return _build_row(row, now)
    return _comment_row(row, now)


def _period_children(period: Period) -> list[BuildEntry | CommentEntry]:
    """Return the builds and comments of ``period``, merged by ``row_sort_key``."""
    return sorted([*period.builds, *period.comments], key=row_sort_key)


def _period_tooltip(period: Period, details: str) -> str:
    lines = [details, f"label: {period.label or NO_VALUE}"]
    if period.from_label and not period.reopened:
        lines.append(f"from: {period.from_label}")
    return "\n".join(lines)


def table_rows(timeline: IssueTimeline) -> list[TableRow]:
    """Return the plain-text table rows of ``timeline``.

    A period's builds and comments, and a build's comments, are children.
    """
    now = timeline.now
    result: list[TableRow] = []
    for row in timeline.rows:
        if isinstance(row, (BuildEntry, CommentEntry)):
            result.append(_child_row(row, now))
            continue
        cells = row_cells(row, now)
        if isinstance(row, PrEvent):
            result.append(TableRow(cells, row.url, row.url))
        elif isinstance(row, Period):
            children = tuple(_child_row(kid, now) for kid in _period_children(row))
            result.append(
                TableRow(cells, _period_tooltip(row, cells[4]), None, children)
            )
        else:
            result.append(TableRow(cells, cells[4], None))
    return result


def _text_lines(row: TimelineRow, now: datetime, depth: int) -> list[str]:
    """Return the text lines of ``row`` and its children, indented by ``depth``."""
    line = "  |  ".join(row_cells(row, now, withhold=True))
    kids: Sequence[TimelineRow] = ()
    kind = ""
    if isinstance(row, BuildEntry):
        line += f"  {console_url(row.build)}"
        kids, kind = row.comments, "build"
    elif isinstance(row, CommentEntry):
        line += f"  {row.url}"
        kind = "comment"
    elif isinstance(row, PrEvent):
        line += f"  {row.url}"
    elif isinstance(row, Period):
        kids = _period_children(row)
    if depth:
        line = "    " * depth + f"{kind}: " + line
    return [line, *(text for kid in kids for text in _text_lines(kid, now, depth + 1))]


def timeline_text(timeline: IssueTimeline) -> str:
    """Return ``timeline`` as text: one line per row, per build and per comment.

    Untrusted comment bodies are withheld (``comment_body``).
    """
    now = timeline.now
    lines = [f"Issue timeline as of {_local(now)}", *notes(timeline)]
    for row in timeline.rows:
        lines.extend(_text_lines(row, now, 0))
    return "\n".join(lines)


_RENAMED_FIELDS: dict[type, dict[str, str]] = {
    FailureComment: {"kind": "failure_kind"},
    PrEvent: {"kind": "pr_kind"},
}
"""JSON names of fields named ``kind``: ``kind`` holds the type name."""


def _to_json(value: object) -> object:
    """Return ``value`` as JSON-ready data; dataclasses carry their type as ``kind``.

    Dataclass instances become objects with ``kind`` (the type name) and every
    field; a field listed in ``_RENAMED_FIELDS`` is written under its new
    name. An untrusted comment's body is withheld (``comment_body``).
    Datetimes become aware UTC ISO 8601; timedeltas become seconds; tuples
    and lists become lists. Other values are returned unchanged.

    Raises:
        ValueError: A dataclass has a field named ``kind`` that
            ``_RENAMED_FIELDS`` does not rename, which would hide its type
            name.
    """
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        if isinstance(value, CommentEntry) and not value.trusted:
            value = dataclasses.replace(value, body=comment_body(value))
        renamed = _RENAMED_FIELDS.get(type(value), {})
        fields = dataclasses.fields(value)
        names = [renamed.get(field.name, field.name) for field in fields]
        if "kind" in names:
            raise ValueError(
                f"{type(value).__name__}: field 'kind' is reserved for the type name"
            )
        return {
            "kind": type(value).__name__,
            **{
                name: _to_json(getattr(value, field.name))
                for name, field in zip(names, fields, strict=True)
            },
        }
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat()
    if isinstance(value, timedelta):
        return value.total_seconds()
    if isinstance(value, (tuple, list)):
        return [_to_json(item) for item in value]
    return value


def timeline_json(timeline: IssueTimeline) -> str:
    """Return ``timeline`` as compact JSON: every field, times in UTC, durations in seconds.

    Untrusted comment bodies are withheld (``comment_body``).
    """
    return json.dumps(_to_json(timeline))
