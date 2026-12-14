"""Workflow phases of one Jenkins build: load, model and text rendering.

Takes plain values (job path, build number), so any front-end can call it.

Phases come from the build's archived ``mcp_coder_*.jsonl`` logs, each paired
on its own, else from the console through the on-disk log cache (a build
without a final result is fetched fresh and not stored). Console times are
naive executor-local asctimes and are corrected with the executor's UTC offset
from a Timestamper prefix; without one this machine's zone is used and a note
says so.

Requests per load: the build, its artifact list, one download per
``mcp_coder_*.jsonl`` file, and the console only when there is no such file.
Artifacts are not cached: cache paths are one ``.txt`` per build and would
collide with the console.

``get_build`` failing raises (there is nothing to show); every later failure
becomes ``BuildPhases.phases_error``.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from typing import Literal

from mcp_coder.jenkins_operations.client import create_jenkins_client
from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.jenkins_operations.log_cache import open_log_cache
from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.jenkins_operations.phase_timeline import (
    PhaseSpan,
    console_offset,
    jsonl_logs,
    phase_rows,
    pipeline_gaps,
    select_phases,
)

from .render import format_duration

MIN_GAP_S = 20.0
PIPELINE = "pipeline time"
OUTSIDE_PHASES = "outside phases"
NO_PHASES_NOTICE = (
    "No phase lines in the archived mcp_coder_*.jsonl logs or the console"
    " (the console needs INFO log level)"
)
RUNNING_NOTICE = (
    "No phase lines in the console yet (the console needs INFO log level);"
    " the mcp_coder_*.jsonl log file is archived when the build ends"
)
LOCAL_ZONE_NOTE = (
    "console times without Jenkins timestamps: read in this machine's time zone"
)
COLUMNS = ("Start", "End", "Duration", "What", "Status", "Self-time")

RowKind = Literal["phase", "pipeline", "outside"]


@dataclass(frozen=True)
class PhaseTimelineRow:
    """One row of a build timeline: a phase, pipeline time or time outside phases.

    Attributes:
        kind: ``phase``, ``pipeline`` (before the first / after the last phase
            line) or ``outside`` (a hole between phases).
        name: The phase name, ``PIPELINE`` or ``OUTSIDE_PHASES``.
        start: Aware UTC.
        end: Aware UTC.
        depth: Number of phases containing this one; 0 for other kinds.
        status: ``ok`` / ``error`` / ``exit`` / ``unfinished``; phases only.
        step: The phase's ``step`` field, when it has one.
        self_time: Phase time minus the phases it contains; phases only.
            LLM time is still included.
    """

    kind: RowKind
    name: str
    start: datetime
    end: datetime
    depth: int = 0
    status: str | None = None
    step: str | None = None
    self_time: timedelta | None = None


@dataclass(frozen=True)
class BuildPhases:
    """The phase timeline of one build.

    Attributes:
        build: The build as Jenkins reports it.
        now: The load time; the end of a running build.
        rows: Sorted by start, longer first on ties.
        source: ``"N mcp_coder log file(s)"`` or ``"console"``; ``None`` when
            the phase part failed.
        outside_total: Every hole between phases, also those below
            ``MIN_GAP_S`` that get no row.
        notes: Notice when there are no phase lines; the time-zone note.
        phases_error: Why the phase part is missing.
    """

    build: BuildInfo
    now: datetime
    rows: tuple[PhaseTimelineRow, ...]
    source: str | None
    outside_total: timedelta
    notes: tuple[str, ...]
    phases_error: str | None


def _utc(t: float) -> datetime:
    return datetime.fromtimestamp(t, UTC)


def _corrected(spans: list[PhaseSpan], console: str) -> tuple[list[PhaseSpan], bool]:
    """Read the console spans' asctimes in the executor's zone.

    ``phase_spans`` read the naive asctime in this machine's zone, so
    ``fromtimestamp`` gives the asctime back, which is then read in the
    executor's zone.

    Returns:
        ``(spans, local_zone)``: the corrected spans; whether this machine's
        zone was used because no Timestamper prefix gave the offset.
    """
    offset = console_offset(console)

    def fix(t: float) -> float:
        naive = datetime.fromtimestamp(t)
        if offset is not None:
            return naive.replace(tzinfo=timezone(offset)).timestamp()
        return naive.astimezone().timestamp()

    fixed = [dataclasses.replace(s, start=fix(s.start), end=fix(s.end)) for s in spans]
    return fixed, offset is None


def _rows(
    spans: list[PhaseSpan], start: float, end: float
) -> tuple[list[PhaseTimelineRow], float]:
    """Turn spans into rows and count the time outside phases.

    Returns:
        ``(rows, outside_s)``: phase, pipeline and outside rows sorted by
        start, longer first on ties; the seconds of every hole between phases.
    """
    rows = [
        PhaseTimelineRow(
            "phase",
            span.name,
            _utc(span.start),
            _utc(span.end),
            depth=depth,
            status=span.status,
            step=span.step,
            self_time=timedelta(seconds=self_s),
        )
        for span, depth, self_s in phase_rows(spans, [])
    ]
    gaps = pipeline_gaps(spans, [], start, end)
    for gap in (gaps.before, gaps.after):
        if gap is not None:
            rows.append(
                PhaseTimelineRow("pipeline", PIPELINE, _utc(gap[0]), _utc(gap[1]))
            )
    rows.extend(
        PhaseTimelineRow("outside", OUTSIDE_PHASES, _utc(a), _utc(b))
        for a, b in gaps.holes
        if b - a >= MIN_GAP_S
    )
    rows.sort(key=lambda r: (r.start, r.start - r.end))
    return rows, sum(b - a for a, b in gaps.holes)


def load_build_phases(job_path: str, number: int, now: datetime) -> BuildPhases:
    """Load the phase timeline of one build.

    Args:
        job_path: Jenkins fullName of the job, e.g. ``A/Executor``.
        number: Build number.
        now: Current time (aware); the end of a running build.

    Returns:
        The timeline; a failure after ``get_build`` is in ``phases_error``.

    Raises:
        JenkinsError: When the build itself cannot be fetched.
    """  # noqa: DOC502 - raised by get_build
    client = create_jenkins_client()
    build = client.get_build(job_path, number)
    running = build.status == "running"
    # "unknown" (not building, no result yet) may still grow: never cache it.
    finished = build.status not in ("running", "unknown")
    start = build.timestamp.timestamp()
    end = start + build.duration_ms / 1000 if build.duration_ms else now.timestamp()

    def failed(reason: str) -> BuildPhases:
        return BuildPhases(build, now, (), None, timedelta(0), (), reason)

    try:
        texts = [
            client.download_artifact(job_path, number, path).decode(
                "utf-8", errors="replace"
            )
            for path in jsonl_logs(client.get_build_artifacts(job_path, number))
        ]
        console = (
            ""
            if texts
            else open_log_cache().get(
                job_path, number, finished, client.get_console_output
            )
        )
        spans, source = select_phases(texts, console)
    except JenkinsError as exc:
        return failed(f"Jenkins: {exc}")
    except (KeyError, ValueError) as exc:
        return failed(f"malformed phase line: {exc!r}")

    notes: list[str] = []
    if source == "console" and spans:
        spans, local_zone = _corrected(spans, console)
        if local_zone:
            notes.append(LOCAL_ZONE_NOTE)
    if not spans:
        notes.append(RUNNING_NOTICE if running else NO_PHASES_NOTICE)
    rows, outside_s = _rows(spans, start, end)
    return BuildPhases(
        build=build,
        now=now,
        rows=tuple(rows),
        source=source,
        outside_total=timedelta(seconds=outside_s),
        notes=tuple(notes),
        phases_error=None,
    )


def row_cells(row: PhaseTimelineRow) -> tuple[str, str, str, str, str, str]:
    """Format one row for the dialog table and Copy as text.

    Returns:
        One cell per ``COLUMNS`` entry; times in this machine's zone.
    """
    what = "  " * row.depth + row.name
    if row.step:
        what += f" step={row.step}"
    return (
        f"{row.start.astimezone():%H:%M:%S}",
        f"{row.end.astimezone():%H:%M:%S}",
        format_duration(row.end - row.start),
        what,
        row.status or "",
        format_duration(row.self_time) if row.self_time is not None else "",
    )


def header_lines(phases: BuildPhases) -> list[str]:
    """Describe the build and the phase part above the rows.

    Returns:
        Build name and status, source, notes, error and time outside phases
        (the last only when there are phase rows).
    """
    build = phases.build
    lines = [f"{build.display_name or f'#{build.number}'}  {build.status}"]
    if phases.source:
        lines.append(f"source: {phases.source}")
    lines.extend(phases.notes)
    if phases.phases_error:
        lines.append(phases.phases_error)
    if any(row.kind == "phase" for row in phases.rows):
        lines.append(f"outside phases: {format_duration(phases.outside_total)}")
    return lines


def build_phases_text(phases: BuildPhases) -> str:
    """Render the whole timeline as plain text.

    Returns:
        The header lines, then one ``"  |  "``-joined line per row.
    """
    lines = header_lines(phases)
    lines.extend("  |  ".join(row_cells(row)) for row in phases.rows)
    return "\n".join(lines)
