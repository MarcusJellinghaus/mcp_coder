"""Label / build mismatch rules (M1–M3) and the wait reason of a pickup label.

Pure function over plain values: the caller resolves labels, steps and builds;
``check_label_mismatch`` decides whether the issue's status label disagrees with
its Jenkins builds. The result carries the reason text, so every caller words
the warning the same.

Rules, first match wins (normal > M3 > M2 > M1 > waiting):

- normal: a ``bot_busy`` label whose step has a running or queued build.
- M3: the step's build ended and the issue was read after its end, yet the
  label is still the step's dispatch or busy label set before that end.
- M2: a build is running whose busy label differs from the status label,
  for longer than the grace period.
- M1: a ``bot_busy`` label with no build of its step running or queued, for
  longer than the grace period (and read after the step's last build ended).
- waiting: a ``bot_pickup`` label with nothing running or queued.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from .models import ExecutorSummary

GRACE_MINUTES = 3


@dataclass(frozen=True)
class StepBuild:
    """One build of a known workflow step, as plain values.

    Attributes:
        step: Workflow step of the build, e.g. "implement"
        number: Build number
        start: Build start time
        end: Build end time; None while running or unknown
        result: ``BuildInfo.status`` ("running", "success", "failure", ...)
        busy_label: Busy label of the step; None for an unknown step
        waiting: Running without an agent yet
    """

    step: str
    number: int
    start: datetime
    end: datetime | None
    result: str
    busy_label: str | None
    waiting: bool = False


@dataclass(frozen=True)
class MismatchFacts:
    """Every input of the mismatch rules.

    Attributes:
        status: Resolved status label of the issue
        category: labels.json category of ``status``
        step: Step of the status label (it is the step's dispatch or busy label)
        dispatch_label: Dispatch label of that step
        busy_label: Busy label of that step
        running: The issue's running build, any step
        queued_steps: Steps of queue items naming the issue
        finished: Newest finished build per step
        reachable: Jenkins answered the last poll
        executors: Executors and queue of the server; None when unknown
        status_first_seen_at: When the current status label was first seen
        issue_read_at: When the issue was last read from GitHub
        now: Current time
    """

    status: str
    category: str | None
    step: str | None
    dispatch_label: str | None
    busy_label: str | None
    running: StepBuild | None
    queued_steps: frozenset[str]
    finished: Mapping[str, StepBuild]
    reachable: bool
    executors: ExecutorSummary | None
    status_first_seen_at: datetime
    issue_read_at: datetime | None
    now: datetime


@dataclass(frozen=True)
class MismatchResult:
    """A fired rule and the text that explains it."""

    kind: Literal["M1", "M2", "M3", "waiting"]
    reason: str


def _read_after(facts: MismatchFacts, build: StepBuild) -> bool:
    """Tell whether the issue was read after ``build`` ended.

    Returns:
        True when the issue read and the build end are known and the read is later.
    """
    return (
        facts.issue_read_at is not None
        and build.end is not None
        and facts.issue_read_at > build.end
    )


def _all_busy(executors: ExecutorSummary) -> bool:
    """Return True when every executor of a server with executors is busy."""
    return executors.busy >= executors.total > 0


def executors_idle(executors: ExecutorSummary) -> bool:
    """Return True when no executor is fully busy and nothing is queued.

    Args:
        executors: Executors and queue of the server.

    Returns:
        True when an executor is free (or the server has none) and the queue
        holds no item.
    """
    return not _all_busy(executors) and executors.queued == 0


def _wait_reason(executors: ExecutorSummary | None) -> str:
    """Explain why a pickup label has nothing running or queued.

    Returns:
        The ``waiting: ...`` reason text.
    """
    if executors is None:
        return "waiting: executors unknown"
    if executors_idle(executors):
        return "waiting: nothing running or queued"
    parts: list[str] = []
    if _all_busy(executors):
        parts.append(f"executors busy {executors.busy}/{executors.total}")
    if executors.queued > 0:
        parts.append(f"queue: {executors.queued}")
    return "waiting: " + "; ".join(parts)


def check_label_mismatch(facts: MismatchFacts) -> MismatchResult | None:
    """Return the first rule the facts fire, or None when label and builds agree.

    Args:
        facts: Label, builds and Jenkins state of one issue.

    Returns:
        The fired rule with its reason text, or None.
    """
    if not facts.reachable:
        return None

    grace = timedelta(minutes=GRACE_MINUTES)
    running = facts.running
    active = ({running.step} if running else set()) | facts.queued_steps

    if facts.category == "bot_busy" and facts.step in active:
        return None

    fin = facts.finished.get(facts.step) if facts.step else None

    if (
        fin is not None
        and fin.end is not None
        and _read_after(facts, fin)
        and facts.status in (facts.busy_label, facts.dispatch_label)
        and facts.status_first_seen_at < fin.end
    ):
        return MismatchResult(
            "M3", f"build #{fin.number} ended {fin.result}, label still {facts.status}"
        )

    if (
        running is not None
        and running.busy_label
        and running.busy_label != facts.status
        and facts.now >= max(facts.status_first_seen_at, running.start) + grace
    ):
        return MismatchResult(
            "M2",
            f"build #{running.number} {running.step} still running, "
            f"label already {facts.status}",
        )

    if (
        facts.category == "bot_busy"
        and facts.step not in active
        and (fin is None or fin.end is None or _read_after(facts, fin))
        and facts.now >= facts.status_first_seen_at + grace
    ):
        reason = "no build running, label is stuck"
        if fin is not None and fin.end is not None:
            reason += (
                f"; last {fin.step} build #{fin.number} ended {fin.result} "
                f"{fin.end.astimezone().strftime('%H:%M')}"
            )
        return MismatchResult("M1", reason)

    if facts.category == "bot_pickup" and running is None and not facts.queued_steps:
        return MismatchResult("waiting", _wait_reason(facts.executors))

    return None
