"""LLM part of one Jenkins build's timeline, read from MLflow.

Turns the build's MLflow runs (``find_build_runs``) into ``LlmStep`` values
with their times, status and tool calls, gives the LLM intervals for the gap
and self-time maths, and the depth at which a step sits in the phase tree.

Returns plain data and does not import ``build_phases``, which imports this
module.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from mcp_coder.jenkins_operations.phase_timeline import Interval
from mcp_coder.llm.mlflow_reader import (
    MlflowRun,
    find_build_runs,
    parse_ts,
    read_step_params,
    read_tool_trace,
    step_numbers,
    tool_timings,
)

NO_END_TIME = "no end time"


@dataclass(frozen=True)
class ToolCall:
    """One tool call of an LLM step.

    Attributes:
        name: The tool name.
        start: Aware UTC start from the call's ``ts``; None without one.
        duration: Set only where a stamped result pairs with the call.
    """

    name: str
    start: datetime | None
    duration: timedelta | None


@dataclass(frozen=True)
class LlmStep:
    """One LLM conversation step of a build.

    Attributes:
        name: The logged ``step_name``, else ``step N``.
        workflow: The logged workflow, or None.
        start: Aware UTC start; None for steps logged without times.
        end: Aware UTC end; an open step ends at its run's end, else at the
            build's end.
        status: The logged status; ``NO_END_TIME`` for an open step.
        tools: The step's tool calls, in trace order.
    """

    name: str
    workflow: str | None
    start: datetime | None
    end: datetime | None
    status: str | None
    tools: tuple[ToolCall, ...]


def is_loaded(error: str | None, store: str | None) -> bool:
    """Tell whether the LLM part loaded.

    The single definition used by ``LlmPart.loaded`` and by the phase model,
    so default-constructed values (no store) count as not loaded.

    Returns:
        True when there is a store and no error.
    """
    return error is None and store is not None


@dataclass(frozen=True)
class LlmPart:
    """The LLM steps of a build, or why they could not be read.

    Attributes:
        steps: Timed steps by start, then untimed steps in run / step order.
        error: The ``StoreProblem`` message, or None.
        store: The MLflow DB path or tracking URI; None when not configured.
    """

    steps: tuple[LlmStep, ...]
    error: str | None
    store: str | None

    @property
    def loaded(self) -> bool:
        """True when the LLM part loaded (``is_loaded``)."""
        return is_loaded(self.error, self.store)


def _utc(value: datetime | None) -> datetime | None:
    """Convert an aware time to UTC.

    Returns:
        The time in UTC; None stays None.
    """
    return value.astimezone(UTC) if value is not None else None


def _tool_calls(trace: list[Any]) -> list[ToolCall]:
    """List the tool calls of a ``tool_trace``.

    Streamed calls come from ``tool_timings``; langchain's blocking
    ``{name, args, result}`` entries (no ``type``) are listed by name only,
    in trace order. A trace holds one kind or the other.

    Returns:
        The tool calls; empty for an empty trace.
    """
    calls = [
        ToolCall(
            name=str(row["name"]) if row["name"] is not None else "",
            start=_utc(parse_ts(row["ts"])),
            duration=(
                timedelta(seconds=row["duration_s"])
                if row["duration_s"] is not None
                else None
            ),
        )
        for row in tool_timings(trace)
    ]
    for entry in trace:
        if (
            isinstance(entry, dict)
            and "name" in entry
            and "args" in entry
            and "type" not in entry
        ):
            calls.append(ToolCall(str(entry["name"]), None, None))
    return calls


def _open_end(run: MlflowRun, start: datetime, build_end: float) -> datetime:
    """End of an open step: its run's end when after the start, else the build's.

    A resumed run keeps the previous end time, which can precede the start.

    Returns:
        The aware UTC end.
    """
    if run.end_ms is not None and run.end_ms / 1000 > start.timestamp():
        return datetime.fromtimestamp(run.end_ms / 1000, UTC)
    return datetime.fromtimestamp(build_end, UTC)


def _step(run: MlflowRun, n: int, build_end: float) -> LlmStep:
    """Read one step of a run.

    Returns:
        The step with its times, status and tool calls.
    """
    params = read_step_params(run.folder, n)
    start = _utc(parse_ts(params.get("started_at")))
    end = _utc(parse_ts(params.get("ended_at")))
    status = params.get("status")
    if start is not None and end is None:
        end = _open_end(run, start, build_end)
        status = NO_END_TIME
    name = params.get("step_name")
    workflow = params.get("workflow")
    return LlmStep(
        name=str(name) if name else f"step {n}",
        workflow=str(workflow) if workflow is not None else None,
        start=start,
        end=end,
        status=str(status) if status is not None else None,
        tools=tuple(_tool_calls(read_tool_trace(run.folder, n))),
    )


def load_llm_part(job_path: str, number: int, build_end: float) -> LlmPart:
    """Load the LLM steps of one Jenkins build from MLflow.

    Args:
        job_path: The Jenkins job path.
        number: The build number.
        build_end: Epoch seconds an open step without a later run end ends
            at (the build's end, or now while it runs).

    Returns:
        The steps, or an empty part carrying the store problem's message.
    """
    found = find_build_runs(job_path, number)
    if found.problem is not None:
        return LlmPart((), found.problem.message, found.store)
    timed: list[LlmStep] = []
    untimed: list[LlmStep] = []
    for run in found.runs:
        for n in step_numbers(run.folder):
            step = _step(run, n, build_end)
            (timed if step.start is not None else untimed).append(step)
    timed.sort(key=lambda s: s.start or datetime.min.replace(tzinfo=UTC))
    return LlmPart(tuple(timed + untimed), None, found.store)


def llm_intervals(part: LlmPart) -> list[Interval]:
    """Epoch-second intervals of the steps that have both times.

    Overlaps are kept; the gap maths takes the union.

    Returns:
        ``(start, end)`` pairs in step order.
    """
    return [
        (step.start.timestamp(), step.end.timestamp())
        for step in part.steps
        if step.start is not None and step.end is not None
    ]


def place(start: float, phases: list[tuple[float, float, int]]) -> int:
    """Depth of a row starting at ``start`` in the phase tree.

    Args:
        start: Epoch seconds.
        phases: ``(start, end, depth)`` of each phase.

    Returns:
        One deeper than the deepest phase containing ``start``; 0 when none
        does.
    """
    depths = [depth for p_start, p_end, depth in phases if p_start <= start <= p_end]
    return max(depths) + 1 if depths else 0
