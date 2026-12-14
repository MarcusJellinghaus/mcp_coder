"""Workflow phases of one Jenkins build: phase-line parsing and timeline maths.

- Phase lines: the ``log_phase`` start/end lines
  (``phase=<name> event=start|end ...``) paired into phase spans, from the
  Jenkins console (naive local ``asctime``) or from the archived
  ``logs/mcp_coder_*.jsonl`` logs that executor builds write at INFO (JSON
  records of the phase logger with an aware UTC ``timestamp``).
- Timeline maths over spans: covered and uncovered time, each phase's
  nesting depth and self-time, and the choice between log files and console.
"""

import json
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import NamedTuple

# The phase lines are written by ``mcp_coder.workflow_utils.phase_log.log_phase``
# and ``PHASE_LOGGER`` is that module's logger name. ``jenkins_operations``
# cannot import ``workflow_utils``, so the format is duplicated here: change
# both together (as ``console_log.LABEL_CHANGE`` says for its emitters).
PHASE_LOGGER = "mcp_coder.workflow_utils.phase_log"

# Console: optional Timestamper prefix, the asctime, anything, then the text
# from ``phase=`` to the end of the line.
_PHASE_LINE = re.compile(
    r"^(?:\[[^\]]*\] )?(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3}) "
    r".*?\b(phase=.*)$"
)
# The phase fields, for console lines and JSON records alike.
_PHASE_FIELDS = re.compile(r"^phase=(\S+) event=(start|end)(.*)$")


def _phase_event(line: str) -> tuple[float, str] | None:
    """Epoch seconds and the ``phase=...`` text of a console phase line or JSON phase record.

    A JSON record counts only when it comes from the phase logger and has an
    aware ``timestamp``; a console line's ``asctime`` is naive local time.
    """
    if line.startswith("{"):
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            return None
        if not isinstance(rec, dict) or rec.get("name") != PHASE_LOGGER:
            return None
        message = str(rec.get("message", ""))
        ts = rec.get("timestamp")
        if not message.startswith("phase=") or not isinstance(ts, str):
            return None
        try:
            moment = datetime.fromisoformat(ts)
        except ValueError:
            return None
        if moment.tzinfo is None:
            return None
        return moment.timestamp(), message
    m = _PHASE_LINE.match(line)
    if not m:
        return None
    moment = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S,%f")
    return moment.timestamp(), m.group(2)


# A console line with both the Timestamper ISO ``Z`` prefix and the asctime.
_STAMPED = re.compile(
    r"^\[(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?)Z\] "
    r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3}) "
)


def console_offset(text: str) -> timedelta | None:
    """The executor's UTC offset: Timestamper prefix minus asctime, rounded to 15 min.

    Uses the first console line that carries both an ISO ``Z`` Timestamper
    prefix (``[YYYY-MM-DDTHH:MM:SS(.fff)Z]``) and an asctime; ``None`` when no
    line does (no Timestamper, or a short ``[HH:MM:SS]`` prefix).

    The offset is asctime minus UTC (``+1:00`` for CET), the sign of a
    ``timezone`` offset, so callers can use ``timezone(offset)``. Rounding
    absorbs the seconds between the prefix and the asctime.

    Returns:
        The offset in whole quarter hours, or ``None`` when no line carries
        both an ISO ``Z`` prefix and an asctime.
    """
    for line in text.splitlines():
        m = _STAMPED.match(line)
        if not m:
            continue
        utc = datetime.fromisoformat(m.group(1))
        local = datetime.strptime(m.group(2), "%Y-%m-%d %H:%M:%S,%f")
        quarters = round((local - utc).total_seconds() / 900)
        return timedelta(minutes=15 * quarters)
    return None


@dataclass(frozen=True)
class PhaseSpan:
    """One phase from a log: epoch seconds, status ok|error|exit|unfinished."""

    name: str
    start: float
    end: float
    status: str
    workflow: str
    step: str | None


def phase_spans(text: str) -> list[PhaseSpan]:
    """Pair the log_phase start/end lines of one log into spans.

    ``text`` is a Jenkins console or one archived ``mcp_coder_*.jsonl`` log;
    other lines are ignored.

    An end line pairs with the latest open start of the same name; an end
    without a start starts ``duration_s`` before it; a start without an end
    is ``unfinished`` and ends at the last phase line.

    Returns:
        The spans sorted by start, longer first on ties.
    """
    open_starts: dict[str, list[tuple[float, dict[str, str]]]] = defaultdict(list)
    spans: list[PhaseSpan] = []
    last: float | None = None
    for line in text.splitlines():
        ev = _phase_event(line)
        if ev is None:
            continue
        m = _PHASE_FIELDS.match(ev[1])
        if not m:
            continue
        ts = ev[0]
        last = ts
        name, event = m.group(1), m.group(2)
        fields = dict(kv.split("=", 1) for kv in m.group(3).split() if "=" in kv)
        if event == "start":
            open_starts[name].append((ts, fields))
            continue
        stack = open_starts[name]
        start = stack.pop()[0] if stack else ts - float(fields["duration_s"])
        spans.append(
            PhaseSpan(
                name,
                start,
                ts,
                fields["status"],
                fields["workflow"],
                fields.get("step"),
            )
        )
    for name, stack in open_starts.items():
        for start, fields in stack:
            spans.append(
                PhaseSpan(
                    name,
                    start,
                    last if last is not None else start,
                    "unfinished",
                    fields["workflow"],
                    fields.get("step"),
                )
            )
    return sorted(spans, key=lambda p: (p.start, -p.end))


Interval = tuple[float, float]

# A start taken from the ``duration_s`` fallback may lie this far before the
# real start; ends are always exact (the end line's time).
CONTAINMENT_TOLERANCE_S = 0.1


def _merged(intervals: list[Interval], lo: float, hi: float) -> list[Interval]:
    """Union of ``intervals`` clipped to ``[lo, hi]``, sorted and disjoint."""
    merged: list[Interval] = []
    for raw_a, raw_b in sorted(intervals):
        a, b = max(raw_a, lo), min(raw_b, hi)
        if b <= a:
            continue
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


def covered_seconds(intervals: list[Interval], lo: float, hi: float) -> float:
    """Length of the union of ``intervals`` clipped to ``[lo, hi]``."""
    return sum(b - a for a, b in _merged(intervals, lo, hi))


def uncovered(intervals: list[Interval], lo: float, hi: float) -> list[Interval]:
    """Parts of ``[lo, hi]`` that no interval covers, in order."""
    holes: list[Interval] = []
    cursor = lo
    for a, b in _merged(intervals, lo, hi):
        if a > cursor:
            holes.append((cursor, a))
        cursor = b
    if hi > cursor:
        holes.append((cursor, hi))
    return holes


def _contains(outer: PhaseSpan, inner: PhaseSpan) -> bool:
    """Whether phase ``inner`` lies inside ``outer`` and is strictly shorter."""
    return bool(
        inner.start >= outer.start - CONTAINMENT_TOLERANCE_S
        and inner.end <= outer.end
        and inner.end - inner.start < outer.end - outer.start
    )


def phase_rows(
    phases: list[PhaseSpan], llm: list[Interval]
) -> list[tuple[PhaseSpan, int, float]]:
    """Each phase with its nesting depth and self-time.

    Self-time is the phase's time minus the union of the phases it contains
    and the LLM turns; depth is the number of phases containing it.

    Returns:
        ``(phase, depth, self_s)`` in ``phases`` order.
    """
    rows: list[tuple[PhaseSpan, int, float]] = []
    for phase in phases:
        inside = [(q.start, q.end) for q in phases if _contains(phase, q)] + llm
        covered = covered_seconds(inside, phase.start, phase.end)
        self_s = max(0.0, (phase.end - phase.start) - covered)
        depth = sum(1 for q in phases if _contains(outer=q, inner=phase))
        rows.append((phase, depth, self_s))
    return rows


class PipelineGaps(NamedTuple):
    """Pipeline time and the holes between phases, as epoch intervals."""

    before: Interval | None
    """``(start, first phase start)``; ``None`` when no phase starts after ``start``."""
    after: Interval | None
    """``(last phase end, end)``; ``None`` when no time follows the last phase."""
    holes: list[Interval]
    """Parts of ``[first, last]`` covered by no phase and no LLM interval."""


def pipeline_gaps(
    phases: list[PhaseSpan], llm: list[Interval], start: float, end: float
) -> PipelineGaps:
    """Time before the first and after the last phase, and the holes between.

    Holes are returned whatever their length: callers apply their own
    minimum-gap filter and labels.

    Args:
        phases: The build's phase spans.
        llm: Other intervals that explain time between phases (LLM turns).
        start: Build start (epoch seconds).
        end: Build end (epoch seconds).

    Returns:
        ``PipelineGaps(None, None, [])`` when there are no phases.
    """
    if not phases:
        return PipelineGaps(None, None, [])
    first = min(p.start for p in phases)
    last = max(p.end for p in phases)
    before = (start, first) if first > start else None
    after = (last, end) if end > last else None
    holes = uncovered([(p.start, p.end) for p in phases] + llm, first, last)
    return PipelineGaps(before, after, holes)


def select_phases(
    jsonl_texts: list[str], console_text: str
) -> tuple[list[PhaseSpan], str]:
    """Phases of a build from its mcp_coder_*.jsonl logs, else from the console.

    Each file is paired on its own before the spans are combined: phase names
    such as ``ci_wait`` repeat across processes. The console is used only
    when there is no file, never together with them.

    Returns:
        ``(spans, source)``: spans sorted by start, longer first on ties;
        ``source`` names where they came from.
    """
    if jsonl_texts:
        spans = [s for text in jsonl_texts for s in phase_spans(text)]
        return (
            sorted(spans, key=lambda p: (p.start, -p.end)),
            f"{len(jsonl_texts)} mcp_coder log file(s)",
        )
    return phase_spans(console_text), "console"


def jsonl_logs(paths: list[str]) -> list[str]:
    """The build's archived mcp_coder_*.jsonl log files among its artifact paths."""
    return [p for p in paths if "/logs/mcp_coder_" in p and p.endswith(".jsonl")]
