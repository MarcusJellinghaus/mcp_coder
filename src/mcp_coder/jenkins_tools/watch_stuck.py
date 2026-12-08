"""Whether a watched entry's label is stuck, by the hub's label / build rules.

Adapter from a watch ``Entry`` to ``check_label_mismatch``, so the watch and the
hub call a label stuck for the same reasons. It fills ``MismatchFacts`` as:

- status and category: the entry's one shown label and its labels.json category;
- step, dispatch and busy label: the workflow mapping lookups of that label;
- running: None. The watch evaluates only while the entry's own build is not
  running, so M2 cannot fire;
- finished: the newest finished build per step from the entry's listed builds;
- executors: None. The watch queries neither the queue nor the overview;
- queued steps: empty, unless an executor build waits for an agent. Such a build
  is still unnamed, so its step is unknowable; it counts as the entry's own step
  queued.

Pure: no clock and no I/O except the ``waiting`` callback. Never import watch
here: that import would be circular.
"""

import dataclasses
from collections.abc import Callable
from datetime import datetime

from mcp_coder.config.workflow_mapping import (
    BUSY_OF_STEP,
    DISPATCH_OF_STEP,
    STEP_OF_LABEL,
)
from mcp_coder.jenkins_operations import BuildInfo
from mcp_coder.jenkins_operations.builds import build_end
from mcp_coder.jenkins_operations.executor import parse_build_name
from mcp_coder.jenkins_operations.label_mismatch import (
    MismatchFacts,
    MismatchResult,
    StepBuild,
    check_label_mismatch,
)

from .watch_issues import Entry
from .watch_labels import Labels

# Results a waiting executor build can silence: it may be the step's next build.
_QUEUE_SENSITIVE = ("M1", "waiting")


def _finished(builds: list[BuildInfo]) -> dict[str, StepBuild]:
    """Newest finished build per step; builds without a parsable name or end are skipped.

    Args:
        builds: Builds, newest first

    Returns:
        Step -> its newest finished build
    """
    result: dict[str, StepBuild] = {}
    for build in builds:
        if build.status in ("running", "unknown"):
            continue
        name = parse_build_name(build.display_name)
        end = build_end(build)
        if name is None or end is None:
            continue
        result.setdefault(
            name.step,
            StepBuild(
                name.step,
                build.number,
                build.timestamp,
                end,
                build.status,
                BUSY_OF_STEP.get(name.step),
            ),
        )
    return result


def stuck_check(
    entry: Entry,
    labels: Labels,
    builds: list[BuildInfo],
    now: datetime,
    waiting: Callable[[], bool] | None,
) -> MismatchResult | None:
    """Apply check_label_mismatch to a watch entry while its own build is not running.

    Args:
        entry: The entry; uses shown, status_first_seen_at and read_at
        labels: Result of load_labels (category of the label)
        builds: The entry's builds from the latest listing, newest first
        now: The watch's utcnow()
        waiting: Whether an executor build waits for an agent (repo.waiting bound
            to the client); None when no executor job is known

    Returns:
        The fired rule (M1, M3, waiting; M2 cannot fire with running=None), or
        None: rule silent, no single shown label, or no first-seen time yet
    """
    if not entry.shown or len(entry.shown) != 1 or entry.status_first_seen_at is None:
        return None
    label = entry.shown[0]
    step = STEP_OF_LABEL.get(label)
    facts = MismatchFacts(
        status=label,
        category=labels.workflow.get(label, {}).get("category"),
        step=step,
        dispatch_label=DISPATCH_OF_STEP.get(step) if step else None,
        busy_label=BUSY_OF_STEP.get(step) if step else None,
        running=None,
        queued_steps=frozenset(),
        finished=_finished(builds),
        reachable=True,
        executors=None,
        status_first_seen_at=entry.status_first_seen_at,
        issue_read_at=entry.read_at,
        now=now,
    )
    result = check_label_mismatch(facts)
    if (
        result is not None
        and result.kind in _QUEUE_SENSITIVE
        and step
        and waiting is not None
        and waiting()
    ):
        result = check_label_mismatch(
            dataclasses.replace(facts, queued_steps=frozenset({step}))
        )
    return result
