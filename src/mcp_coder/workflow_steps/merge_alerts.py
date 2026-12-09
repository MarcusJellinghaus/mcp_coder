"""Code-scanning alert gate shared by auto-merge and gh-tool merge-pr.

Waits for the CodeQL run on the PR's head ref, then reads the PR's code-scanning
alerts and returns a verdict that each caller maps to its own result.
"""

import logging
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from mcp_coder.mcp_workspace_github import (
    CIResultsManager,
    GithubException,
    PRFeedback,
    PullRequestManager,
)
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.constants import (
    CI_EXPECTED_SHA_MAX_POLL_ATTEMPTS,
    CI_LOOKUP_FAILED_MAX_POLL_ATTEMPTS,
    CI_POLL_INTERVAL_SECONDS,
    CODE_SCANNING_MAX_POLL_ATTEMPTS,
)
from mcp_coder.workflow_utils.failure_handling import exception_summary
from mcp_coder.workflow_utils.github_target import Target, manager_kwargs
from mcp_coder.workflow_utils.phase_log import log_phase
from mcp_coder.workflow_utils.rate_limit import as_rate_limit, log_rate_limit_stop

logger = logging.getLogger(__name__)

__all__ = ["AlertGateResult", "run_alert_gate"]

AlertVerdict = Literal["clear", "alerts", "check_failed", "rate_limited"]


@dataclass(frozen=True)
class AlertGateResult:
    """Verdict of the alert gate; each caller maps it to its own result.

    Attributes:
        verdict: ``clear``, ``alerts``, ``check_failed`` or ``rate_limited``.
        detail: Why the alert check failed, for ``check_failed``.
        feedback: The ``get_pr_feedback`` result, when it was read.
        rate_limit_reset: When the GitHub rate limit resets, if known, for
            ``rate_limited``.
    """

    verdict: AlertVerdict
    detail: str | None = None
    feedback: PRFeedback | None = None
    rate_limit_reset: datetime | None = None


@log_phase("code_scanning_wait")
def _wait_for_code_scanning(target: Target, pr_number: int, sha: str) -> str | None:
    """Wait for the CodeQL run on the PR's head ref to finish.

    The auto-merge CI poll filters by branch, which never returns the CodeQL
    run, so it is looked up by ``refs/pull/N/head``. Only a run on ``sha``
    counts. A repo without CodeQL looks the same as a run not started yet.

    Args:
        target: Project directory or GitHub repo URL.
        pr_number: Number of the PR.
        sha: Commit about to be merged.

    Returns:
        Why the alert check failed, or None to go on and read alerts.
    """
    manager = CIResultsManager(**manager_kwargs(target))
    no_run = lookup_failed = 0
    for attempt in range(CODE_SCANNING_MAX_POLL_ATTEMPTS):
        if attempt:
            time.sleep(CI_POLL_INTERVAL_SECONDS)
        ci_status = manager.get_latest_ci_status(f"refs/pull/{pr_number}/head")
        # Checked first: a failed lookup also has an empty run.
        if ci_status.get("lookup_failed"):
            lookup_failed += 1
            if lookup_failed >= CI_LOOKUP_FAILED_MAX_POLL_ATTEMPTS:
                error = ci_status.get("lookup_error", "unknown error")
                return f"code-scanning run lookup failed: {error}"
            continue
        lookup_failed = 0
        run = ci_status["run"]
        if run.get("commit_sha") != sha:
            no_run += 1
            if no_run >= CI_EXPECTED_SHA_MAX_POLL_ATTEMPTS:
                logger.warning(
                    "Auto-merge: no code-scanning run found for %s; "
                    "reading alerts anyway",
                    sha,
                )
                return None
        elif run.get("status") == "completed":
            conclusion = run.get("conclusion")
            if conclusion == "success":
                return None
            return f"code-scanning run concluded {conclusion}"
    return "code-scanning run did not complete successfully in time"


def run_alert_gate(target: Target, pr_number: int, sha: str) -> AlertGateResult:
    """Wait for CodeQL on ``sha``, then read the PR's code-scanning alerts.

    A rate limit or a 401/403 ``GithubException`` raised here propagates to
    the caller; a rate limit reported in the alerts section is logged here.

    Args:
        target: Project directory or GitHub repo URL.
        pr_number: Number of the PR.
        sha: Commit about to be merged.

    Returns:
        ``clear`` to merge; ``alerts`` for an open alert; ``check_failed``
        with the reason; ``rate_limited`` for a rate limit on the alerts read.
    """
    try:
        reason = _wait_for_code_scanning(target, pr_number, sha)
        if reason is not None:
            return AlertGateResult("check_failed", reason)
        # No include_alerts keyword: an unknown one on an old mcp-workspace would
        # be swallowed by its error handler into clean-looking feedback.
        feedback = PullRequestManager(**manager_kwargs(target)).get_pr_feedback(
            pr_number
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught
        status_code = exc.status if isinstance(exc, GithubException) else None
        if as_rate_limit(exc) is not None or status_code in (401, 403):
            raise
        return AlertGateResult("check_failed", exception_summary(exc))

    unavailable = feedback["unavailable"].get("alerts")
    if unavailable is not None:
        rate_limit = as_rate_limit(unavailable)
        if rate_limit is None:
            return AlertGateResult(
                "check_failed", exception_summary(unavailable), feedback
            )
        log_rate_limit_stop(rate_limit)
        return AlertGateResult(
            "rate_limited", None, feedback, rate_limit_reset=rate_limit.reset_at
        )
    if feedback["alerts"]:
        logger.log(
            OUTPUT,
            "Auto-merge: %d open code-scanning alert(s) on PR #%d — not merging",
            len(feedback["alerts"]),
            pr_number,
        )
        return AlertGateResult("alerts", None, feedback)
    skipped = feedback["skipped"].get("alerts")
    if skipped is not None:
        logger.warning(
            "alerts not checked (status %s); the token may lack "
            "`Code scanning alerts: Read`, or code scanning is not enabled",
            getattr(skipped, "status", None),
        )
    return AlertGateResult("clear", None, feedback)
