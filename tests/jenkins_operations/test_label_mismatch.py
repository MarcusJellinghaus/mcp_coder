"""Table tests for the label / build mismatch rules."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from mcp_coder.jenkins_operations.label_mismatch import (
    GRACE_MINUTES,
    MismatchFacts,
    MismatchResult,
    StepBuild,
    check_label_mismatch,
    executors_idle,
)
from mcp_coder.jenkins_operations.models import ExecutorSummary

T0 = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)

PLAN_READY = "status-05:plan-ready"
IMPLEMENTING = "status-06:implementing"
CODE_REVIEW = "status-07:code-review"
PR_CREATING = "status-09:pr-creating"


def _minutes(n: float) -> datetime:
    return T0 + timedelta(minutes=n)


RUNNING_IMPLEMENT = StepBuild(
    step="implement",
    number=412,
    start=T0,
    end=None,
    result="running",
    busy_label=IMPLEMENTING,
)
RUNNING_CREATE_PR = StepBuild(
    step="create-pr",
    number=500,
    start=T0,
    end=None,
    result="running",
    busy_label=PR_CREATING,
)
FINISHED_IMPLEMENT = StepBuild(
    step="implement",
    number=411,
    start=_minutes(-30),
    end=_minutes(-5),
    result="failure",
    busy_label=IMPLEMENTING,
)
FINISHED_END_LOCAL = _minutes(-5).astimezone().strftime("%H:%M")

# Busy label of the implement step, nothing running or queued, 1 min old.
BASE = MismatchFacts(
    status=IMPLEMENTING,
    category="bot_busy",
    step="implement",
    dispatch_label=PLAN_READY,
    busy_label=IMPLEMENTING,
    running=None,
    queued_steps=frozenset(),
    finished={},
    reachable=True,
    executors=ExecutorSummary(busy=1, total=2, queued=0),
    status_first_seen_at=T0,
    issue_read_at=T0,
    now=_minutes(1),
)

PICKUP: dict[str, Any] = {"status": PLAN_READY, "category": "bot_pickup"}
HUMAN: dict[str, Any] = {
    "status": CODE_REVIEW,
    "category": "human_action",
    "step": None,
    "dispatch_label": None,
    "busy_label": None,
}

M3_CASE: dict[str, Any] = {
    "finished": {"implement": FINISHED_IMPLEMENT},
    "status_first_seen_at": _minutes(-20),
    "issue_read_at": T0,
    "now": T0,
}

# Rows that fire a rule: (changes to BASE, expected kind, expected reason).
FIRING = [
    pytest.param(
        {"running": RUNNING_CREATE_PR, "now": _minutes(60)},
        "M2",
        f"build #500 create-pr still running, label already {IMPLEMENTING}",
        id="running-other-step-is-not-normal",
    ),
    pytest.param(
        M3_CASE,
        "M3",
        f"build #411 ended failure, label still {IMPLEMENTING}",
        id="m3-failed-build-label-unchanged",
    ),
    pytest.param(
        {**M3_CASE, "status": PLAN_READY, "category": "bot_pickup"},
        "M3",
        f"build #411 ended failure, label still {PLAN_READY}",
        id="m3-dispatch-label-unchanged",
    ),
    pytest.param(
        {
            **M3_CASE,
            "running": replace(RUNNING_CREATE_PR, start=_minutes(-30)),
            "now": _minutes(60),
        },
        "M3",
        f"build #411 ended failure, label still {IMPLEMENTING}",
        id="m3-beats-m2-and-m1",
    ),
    pytest.param(
        {
            **HUMAN,
            "running": RUNNING_IMPLEMENT,
            "status_first_seen_at": _minutes(-60),
            "now": _minutes(GRACE_MINUTES),
        },
        "M2",
        f"build #412 implement still running, label already {CODE_REVIEW}",
        id="m2-after-grace-from-late-start",
    ),
    pytest.param(
        {
            **HUMAN,
            "running": replace(RUNNING_IMPLEMENT, start=_minutes(-60)),
            "now": _minutes(GRACE_MINUTES),
        },
        "M2",
        f"build #412 implement still running, label already {CODE_REVIEW}",
        id="m2-after-grace-from-first-seen",
    ),
    pytest.param(
        {
            **PICKUP,
            "running": RUNNING_IMPLEMENT,
            "now": _minutes(GRACE_MINUTES),
        },
        "M2",
        f"build #412 implement still running, label already {PLAN_READY}",
        id="m2-dispatch-label-left-by-rate-limited-write",
    ),
    pytest.param(
        {"now": _minutes(GRACE_MINUTES)},
        "M1",
        "no build running, label is stuck",
        id="m1-after-grace",
    ),
    pytest.param(
        {
            "finished": {"implement": FINISHED_IMPLEMENT},
            "status_first_seen_at": _minutes(-2),
            "issue_read_at": T0,
            "now": _minutes(60),
        },
        "M1",
        "no build running, label is stuck; "
        f"last implement build #411 ended failure {FINISHED_END_LOCAL}",
        id="m1-read-after-finished-build",
    ),
    pytest.param(
        {**PICKUP, "executors": ExecutorSummary(busy=2, total=2, queued=3)},
        "waiting",
        "waiting: executors busy 2/2; queue: 3",
        id="waiting-executors-busy-and-queue",
    ),
    pytest.param(
        {
            **PICKUP,
            "executors": ExecutorSummary(busy=5, total=7, queued=0),
            "capacity": 5,
        },
        "waiting",
        "waiting: executors busy 5/5",
        id="waiting-executors-busy-at-capacity",
    ),
    pytest.param(
        {
            **PICKUP,
            "executors": ExecutorSummary(busy=6, total=7, queued=0),
            "capacity": 5,
        },
        "waiting",
        "waiting: executors busy 6/5",
        id="waiting-executors-busy-above-capacity",
    ),
    pytest.param(
        {**PICKUP, "executors": ExecutorSummary(busy=1, total=2, queued=1)},
        "waiting",
        "waiting: queue: 1",
        id="waiting-queue-only",
    ),
    pytest.param(
        {**PICKUP, "executors": ExecutorSummary(busy=1, total=2, queued=0)},
        "waiting",
        "waiting: nothing running or queued",
        id="waiting-nothing",
    ),
    pytest.param(
        {**PICKUP, "executors": None},
        "waiting",
        "waiting: executors unknown",
        id="waiting-executors-unknown",
    ),
]

# Rows where label and builds agree, or a rule has not fired yet.
QUIET = [
    pytest.param(
        {"running": RUNNING_IMPLEMENT, "now": _minutes(60)},
        id="normal-running-build-of-step",
    ),
    pytest.param(
        {"queued_steps": frozenset({"implement"}), "now": _minutes(60)},
        id="normal-queued-step-only",
    ),
    pytest.param(
        {**M3_CASE, "status_first_seen_at": _minutes(-2)},
        id="redispatch-after-failure-is-not-m3",
    ),
    pytest.param(
        {
            **HUMAN,
            "running": RUNNING_IMPLEMENT,
            "now": _minutes(GRACE_MINUTES - 1),
        },
        id="m2-within-grace",
    ),
    pytest.param(
        {
            **HUMAN,
            "running": RUNNING_IMPLEMENT,
            "status_first_seen_at": _minutes(-60),
            "now": _minutes(GRACE_MINUTES - 1),
        },
        id="m2-late-start-delays-grace",
    ),
    pytest.param(
        {**PICKUP, "running": RUNNING_IMPLEMENT, "now": _minutes(GRACE_MINUTES - 1)},
        id="m2-dispatch-label-within-grace",
    ),
    pytest.param(
        {"now": _minutes(GRACE_MINUTES - 1)},
        id="m1-within-grace",
    ),
    pytest.param(
        {"now": T0 + timedelta(minutes=GRACE_MINUTES, seconds=-1)},
        id="m1-busy-label-at-hub-start",
    ),
    pytest.param(
        {
            "finished": {"implement": FINISHED_IMPLEMENT},
            "status_first_seen_at": _minutes(-60),
            "issue_read_at": _minutes(-10),
            "now": _minutes(60),
        },
        id="m1-no-read-after-finished-build",
    ),
    pytest.param(
        {
            "finished": {"implement": FINISHED_IMPLEMENT},
            "status_first_seen_at": _minutes(-60),
            "issue_read_at": None,
            "now": _minutes(60),
        },
        id="m1-never-read",
    ),
    pytest.param(
        {**PICKUP, "queued_steps": frozenset({"implement"})},
        id="pickup-queued",
    ),
    pytest.param(
        {**HUMAN, "now": _minutes(60)},
        id="human-action-nothing-running",
    ),
]


@pytest.mark.parametrize(("changes", "kind", "reason"), FIRING)
def test_rule_fires(changes: dict[str, Any], kind: str, reason: str) -> None:
    """Each firing row yields its rule and reason text."""
    facts = replace(BASE, **changes)
    assert check_label_mismatch(facts) == MismatchResult(kind, reason)  # type: ignore[arg-type]


@pytest.mark.parametrize("changes", QUIET)
def test_no_rule_fires(changes: dict[str, Any]) -> None:
    """Agreeing or not-yet-due rows yield None."""
    assert check_label_mismatch(replace(BASE, **changes)) is None


@pytest.mark.parametrize(("changes", "kind", "reason"), FIRING)
def test_unreachable_fires_nothing(
    changes: dict[str, Any], kind: str, reason: str
) -> None:
    """With Jenkins unreachable no rule fires."""
    del kind, reason
    facts = replace(BASE, **changes, reachable=False)
    assert check_label_mismatch(facts) is None


@pytest.mark.parametrize(
    ("executors", "capacity", "idle"),
    [
        (ExecutorSummary(busy=2, total=2, queued=0), None, False),
        (ExecutorSummary(busy=1, total=2, queued=1), None, False),
        (ExecutorSummary(busy=2, total=2, queued=3), None, False),
        (ExecutorSummary(busy=1, total=2, queued=0), None, True),
        (ExecutorSummary(busy=0, total=0, queued=0), None, True),
        (ExecutorSummary(busy=5, total=7, queued=0), 5, False),
        (ExecutorSummary(busy=6, total=7, queued=0), 5, False),
        (ExecutorSummary(busy=2, total=2, queued=0), 5, True),
    ],
    ids=[
        "all-busy",
        "queued",
        "busy-and-queued",
        "free-executor",
        "no-executors",
        "at-capacity",
        "above-capacity",
        "capacity-replaces-total",
    ],
)
def test_executors_idle(
    executors: ExecutorSummary, capacity: int | None, idle: bool
) -> None:
    """Idle: busy below the limit (capacity, else total) and nothing queued."""
    assert executors_idle(executors, capacity=capacity) is idle
