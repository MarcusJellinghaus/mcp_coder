"""Implementation-lane safety gates for the shared review engine.

These gates are pure logic that returns ``(reason, details)`` tuples: the round
loop in :mod:`core` calls each at a single thin call site and turns a blocking
result into a ``review_abort``. Message-building (open-task listing / capping,
the malformed-tracker cause) lives here, not in ``core.py``, so the core loop
stays under its line budget.

Gate 1 (:func:`check_open_tasks_gate`) is the pre-flight open-tasks check: it
refuses to start ``review-implementation`` when ``pr_info/TASK_TRACKER.md`` has
unchecked ``## Tasks`` items and points the human at ``/implementation_finalise``.

Gate 2 (:func:`check_ci_proven_gate`) is the exit guard on the final dismiss
gate: it refuses the success label unless CI is *proven* green
(``CIStatus.PASSED``), rather than merely "not obviously red". Both gates are
gated on ``config.enforce_implementation_gates`` (the caller checks the flag for
Gate 2) and are a no-op for the plan lane.
"""

from pathlib import Path

from mcp_coder.checks.branch_status import CIStatus, collect_branch_status
from mcp_coder.checks.ci_policy import assess_ci
from mcp_coder.workflow_utils.phase_log import log_phase
from mcp_coder.workflow_utils.task_tracker import (
    TaskTrackerFileNotFoundError,
    get_incomplete_tasks,
)

from .config import ReviewConfig

# Cap the open-task listing in the failure comment so a large tracker does not
# produce an unreadable wall of text; the total count is still reported.
MAX_LISTED_TASKS = 10

# Per-status wording for check_ci_proven_gate's ci_unknown case. Only
# UNAVAILABLE's message mentions the GitHub token; the others are transient or
# missing-CI conditions where re-running is the right first move.
_CI_UNKNOWN_MESSAGES: dict[CIStatus, str] = {
    CIStatus.PENDING: (
        "CI has not finished for the latest commit — re-run the review "
        "once CI completes."
    ),
    CIStatus.UNKNOWN: (
        "CI status could not be collected (GitHub lookup failed) — re-run "
        "the review; if it persists, check GitHub API availability and "
        "rate limits."
    ),
    CIStatus.UNAVAILABLE: (
        "CI status is unavailable — check the GitHub token and its permissions."
    ),
    CIStatus.NOT_CONFIGURED: (
        "No CI runs were found, or status could not be collected — re-run "
        "the review; if it persists, check that the repo has a CI "
        "workflow."
    ),
}

_CI_UNKNOWN_GENERIC_MESSAGE = (
    "could not be proven green — re-run the review; if it persists, "
    "investigate the CI status collector."
)


def check_open_tasks_gate(
    config: ReviewConfig, project_dir: Path
) -> tuple[str | None, str | None]:
    """Entry gate: block the run when ``## Tasks`` has unchecked items.

    Args:
        config: The review workflow config; the gate is skipped entirely unless
            ``config.enforce_implementation_gates`` is set (plan lane → no-op).
        project_dir: Repository root; the tracker is read from
            ``project_dir / "pr_info"``.

    Returns:
        ``(None, None)`` to proceed, or ``("tasks", <details>)`` to block the
        run — where ``<details>`` is a human-readable cause line for the failure
        comment (open-task listing, or the malformed-tracker cause).
    """
    if not config.enforce_implementation_gates:
        return None, None
    with log_phase("open_tasks_gate") as phase:
        try:
            tasks = get_incomplete_tasks(str(project_dir / "pr_info"))
        except TaskTrackerFileNotFoundError:
            # No tracker → nothing to enforce; mirrors create_pr's skip behaviour.
            return None, None
        except Exception as exc:  # pylint: disable=broad-exception-caught
            # No ``## Tasks`` section (TaskTrackerSectionNotFoundError) or any
            # other read failure: block, naming the cause.
            # `/implementation_finalise` operates on a well-formed tracker and
            # will not repair the structure.
            phase.fail()
            return "tasks", (
                f"`pr_info/TASK_TRACKER.md` could not be read as a task list "
                f"({exc}) — fix the tracker structure; "
                f"`/implementation_finalise` will not repair this."
            )
        if not tasks:
            return None, None
        shown = tasks[:MAX_LISTED_TASKS]
        more = len(tasks) - len(shown)
        listing = ", ".join(shown) + (f" … and {more} more" if more else "")
        phase.fail()
        return "tasks", (
            f"{len(tasks)} open task(s) in `pr_info/TASK_TRACKER.md`: "
            f"{listing} — run `/implementation_finalise`."
        )


def check_ci_proven_gate(project_dir: Path) -> tuple[str | None, str | None]:
    """Exit guard: refuse the success label unless CI is *proven* green.

    Makes exactly one fresh ``collect_branch_status`` call (no retry loop — "how
    long to wait for CI" is owned by the CI step's poll cap) and runs the
    observed status through :func:`assess_ci` with ``require_proven=True``. Only
    ``CIStatus.PASSED`` proves green; ``FAILED`` is the existing determinably-red
    ``"ci"`` case, and every other status (``PENDING``, ``NOT_CONFIGURED``,
    ``UNKNOWN``, ``UNAVAILABLE``, or any future member) is ``"ci_unknown"`` —
    "could not tell" — with a per-status recovery hint from
    ``_CI_UNKNOWN_MESSAGES``: only ``UNAVAILABLE`` points at the GitHub token,
    the others suggest re-running or checking that CI is configured, and any
    unlisted status falls back to a generic, token-free message.

    The caller gates this on ``config.enforce_implementation_gates``, so this
    function itself takes only ``project_dir`` (kept pure and testable).

    Args:
        project_dir: Repository root; branch status is collected for this repo.

    Returns:
        ``(None, None)`` when CI is proven green (proceed to success),
        ``("ci", <details>)`` when CI is determinably red, or
        ``("ci_unknown", <details>)`` when it could not be proven green — where
        ``<details>`` names the observed CI status.
    """
    with log_phase("ci_proven_gate") as phase:
        status = collect_branch_status(project_dir).ci_status
        verdict = assess_ci(status, require_proven=True)
        if verdict == "ok":
            return None, None
        phase.fail()
        if verdict == "failed":
            return "ci", (
                f"CI status is `{status.value}` — CI ran and failed. "
                f"Fix the failing code, then re-run the review."
            )
        message = _CI_UNKNOWN_MESSAGES.get(status, _CI_UNKNOWN_GENERIC_MESSAGE)
        return "ci_unknown", f"CI status is `{status.value}` — {message}"
