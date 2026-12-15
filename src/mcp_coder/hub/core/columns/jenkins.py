"""Jenkins column: the row's newest build, from ``JENKINS_CELL``.

Every render function is a pure function of one ``RowView``. Times are shown
in local time.
"""

from __future__ import annotations

from mcp_coder.jenkins_operations.console_log import (
    TRACEBACK_HEADER,
    LogExcerpt,
    strip_timestamp,
)
from mcp_coder.jenkins_operations.executor import parse_build_name

from ..assess.jenkins_cell import JENKINS_CELL
from ..model import RowView
from ..sources.jenkins import EXECUTORS, JENKINS
from .base import ColumnSpec

WAITING_BG = "#fff3cd"
RUNNING_BG = "#cfe2ff"
SUCCESS_BG = "#d1e7dd"
FAILED_BG = "#f8d7da"

SUCCESS_MARK = "✓"
"""Jenkins cell mark of a successful newest build."""

FAILURE_MARK = "✗"
"""Jenkins cell mark of a finished newest build that did not succeed."""

MAX_TOOLTIP_LOG_WIDTH = 150
"""Characters of the tooltip ``log:`` line's text before it is cut with ``…``."""


def jenkins_text(row: RowView) -> str:
    """Return ``#<n> · waiting``, ``#<n> · <m> min``, ``#<n> ✓`` or ``#<n> ✗ <status>``."""
    cell = row.cells.get(JENKINS_CELL)
    if cell is None:
        return ""
    if cell.status == "running":
        if cell.waiting:
            return f"#{cell.number} · waiting"
        return f"#{cell.number} · {cell.running_minutes or 0} min"
    if cell.status == "success":
        return f"#{cell.number} {SUCCESS_MARK}"
    return f"#{cell.number} {FAILURE_MARK} {cell.status}"


def jenkins_background(row: RowView) -> str | None:
    """Return yellow (waiting), blue (running), green (success), else red."""
    cell = row.cells.get(JENKINS_CELL)
    if cell is None:
        return None
    if cell.status == "running":
        return WAITING_BG if cell.waiting else RUNNING_BG
    return SUCCESS_BG if cell.status == "success" else FAILED_BG


def _log_line(excerpt: LogExcerpt) -> str | None:
    """Return ``log: <line> (+N more)`` for the tooltip; ``None`` without a line.

    The line is the first ``error`` match, else the first match, never a
    traceback header; its Timestamper prefix is stripped and it is cut at
    ``MAX_TOOLTIP_LOG_WIDTH``. ``N`` counts the other matches of the log.
    """
    candidates = [
        match
        for match in excerpt.matches
        if strip_timestamp(match.text).strip() != TRACEBACK_HEADER
    ]
    if not candidates:
        return None
    pick = next((match for match in candidates if match.kind == "error"), candidates[0])
    text = strip_timestamp(pick.text).strip()
    if len(text) > MAX_TOOLTIP_LOG_WIDTH:
        text = text[:MAX_TOOLTIP_LOG_WIDTH] + "…"
    more = excerpt.total - 1
    return f"log: {text}" + (f" (+{more} more)" if more else "")


def jenkins_tooltip(row: RowView) -> str | None:
    """Return step, start, duration, result, label, log lines; ``None`` without a build.

    The label line shows the build name parsed into repo / issue / step, or
    the raw LABEL / display name when it does not parse. A ``log:`` line
    follows when the cell carries a log excerpt with a line to show.
    """
    cell = row.cells.get(JENKINS_CELL)
    if cell is None:
        return None
    lines: list[str] = []
    if cell.step is not None:
        lines.append(f"step: {cell.step}")
    lines.append(f"started: {cell.start.astimezone():%H:%M}")
    if cell.status == "running":
        lines.append("duration: running")
    elif cell.duration_ms is not None:
        lines.append(f"duration: {cell.duration_ms // 60_000} min")
    lines.append(f"result: {cell.status}")
    parsed = parse_build_name(cell.label)
    if parsed is None:
        lines.append(f"label: {cell.label}")
    else:
        lines.append(f"label: {parsed.repo} / #{parsed.issue} / {parsed.step}")
    if cell.excerpt is not None:
        log_line = _log_line(cell.excerpt)
        if log_line is not None:
            lines.append(log_line)
    return "\n".join(lines)


def jenkins_filter_values(row: RowView) -> tuple[str, ...]:
    """Return the build result, plus ``waiting`` for a waiting build; ``""`` without one.

    Never the cell text: it carries the build number, one value per build.
    """
    cell = row.cells.get(JENKINS_CELL)
    if cell is None:
        return ("",)
    return (cell.status, "waiting") if cell.waiting else (cell.status,)


def jenkins_sort(row: RowView) -> tuple[int, int]:
    """Return ``(0, 0)`` without a build, else ``(1, build number)``."""
    cell = row.cells.get(JENKINS_CELL)
    return (0, 0) if cell is None else (1, cell.number)


def jenkins_link(row: RowView) -> str | None:
    """Return ``#<build number>``; ``None`` without a build."""
    cell = row.cells.get(JENKINS_CELL)
    return None if cell is None else f"#{cell.number}"


JENKINS_COLUMN = ColumnSpec(
    id="jenkins",
    header="Jenkins",
    order=45,
    width=130,
    default_visible=True,
    parts=frozenset({JENKINS.name, EXECUTORS.name}),
    text=jenkins_text,
    sort_key=jenkins_sort,
    background=jenkins_background,
    tooltip=jenkins_tooltip,
    double_click=("open_console",),
    filter_values=jenkins_filter_values,
    link=jenkins_link,
)
