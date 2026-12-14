"""Issue timeline renderers: table rows for the hub dialog and plain text.

Both renderers share one cell formatter, ``row_cells``, and one note builder,
``notes``. Times are shown in local time. No Qt and no ``hub`` imports.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from mcp_coder.jenkins_operations.models import BuildInfo

from .timeline import (
    BuildEntry,
    CommentEntry,
    IssueTimeline,
    Period,
    StateChange,
    TimelineRow,
    label_category,
)

COLUMNS = ("Start", "Duration", "Phase", "Who", "Details")
PHASE_OF_CATEGORY = {
    "bot_pickup": "waiting for coordinator",
    "bot_busy": "bot working",
    "human_action": "waiting for human",
}
NO_VALUE = "—"

_TIME_FORMAT = "%Y-%m-%d %H:%M"

Cells = tuple[str, str, str, str, str]


@dataclass(frozen=True)
class TableRow:
    """One row of the timeline table, with its child rows.

    Attributes:
        cells: The texts of ``COLUMNS``.
        tooltip: Plain text: full label names, or a build's console URL.
        url: Console page of a build row; ``None`` for other rows.
        children: The builds of a ``bot_busy`` period.
    """

    cells: Cells
    tooltip: str
    url: str | None
    children: tuple[TableRow, ...] = ()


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


def row_cells(row: TimelineRow, now: datetime) -> Cells:
    """Return the ``COLUMNS`` texts of ``row``.

    Args:
        row: A timeline row.
        now: Load time; the current period's duration is shown "as of" it.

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
        return (_local(row.at) if row.at else "", "", "", _human_who(row.author), "")
    build = row.build
    return (
        _local(build.timestamp),
        _build_duration(build),
        "",
        "",
        f"{row.step} #{build.number}  {build.status}",
    )


def notes(timeline: IssueTimeline) -> list[str]:
    """Return the note lines of ``timeline``: part errors, Jenkins note, no history.

    The Jenkins note is only shown when the Jenkins part loaded.
    """
    lines: list[str] = []
    if timeline.github_error:
        lines.append(f"GitHub: {timeline.github_error}")
    if timeline.jenkins_error:
        lines.append(f"Jenkins: {timeline.jenkins_error}")
    elif timeline.jenkins_note:
        lines.append(timeline.jenkins_note)
    if not timeline.rows and not timeline.github_error and not timeline.jenkins_error:
        lines.append("no history")
    return lines


def _build_row(entry: BuildEntry, now: datetime) -> TableRow:
    url = console_url(entry.build)
    return TableRow(row_cells(entry, now), url, url)


def _period_tooltip(period: Period, details: str) -> str:
    lines = [details, f"label: {period.label or NO_VALUE}"]
    if period.from_label and not period.reopened:
        lines.append(f"from: {period.from_label}")
    return "\n".join(lines)


def table_rows(timeline: IssueTimeline) -> list[TableRow]:
    """Return the plain-text table rows of ``timeline``; builds of a period are children."""
    result: list[TableRow] = []
    for row in timeline.rows:
        if isinstance(row, BuildEntry):
            result.append(_build_row(row, timeline.now))
            continue
        cells = row_cells(row, timeline.now)
        if isinstance(row, Period):
            children = tuple(_build_row(entry, timeline.now) for entry in row.builds)
            result.append(
                TableRow(cells, _period_tooltip(row, cells[4]), None, children)
            )
        else:
            result.append(TableRow(cells, cells[4], None))
    return result


def timeline_text(timeline: IssueTimeline) -> str:
    """Return ``timeline`` as full-detail text, one line per row and per build."""
    now = timeline.now
    lines = [f"Issue timeline as of {_local(now)}", *notes(timeline)]
    for row in timeline.rows:
        line = "  |  ".join(row_cells(row, now))
        if isinstance(row, BuildEntry):
            line += f"  {console_url(row.build)}"
        lines.append(line)
        if isinstance(row, Period):
            lines.extend(
                "    build: "
                + "  |  ".join(row_cells(entry, now))
                + f"  {console_url(entry.build)}"
                for entry in row.builds
            )
    return "\n".join(lines)
