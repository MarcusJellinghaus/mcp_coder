"""Poll GitHub for the CI result of a branch, or for a new CI run after a push."""

import logging
import time

from mcp_coder.mcp_workspace_github import CIResultsManager, CIStatusData
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_utils.phase_log import log_phase

from .ci_errors import _classify_ci_exception
from .constants import (
    CI_EXPECTED_SHA_MAX_POLL_ATTEMPTS,
    CI_LOOKUP_FAILED_MAX_POLL_ATTEMPTS,
    CI_MAX_POLL_ATTEMPTS,
    CI_NEW_RUN_MAX_POLL_ATTEMPTS,
    CI_NEW_RUN_POLL_INTERVAL_SECONDS,
    CI_POLL_INTERVAL_SECONDS,
)

logger = logging.getLogger(__name__)


def _short_sha(sha: str) -> str:
    """Return first 7 characters of SHA for display.

    Args:
        sha: Full SHA string or "unknown"

    Returns:
        First 7 characters of SHA, or "unknown" if input is empty/unknown
    """
    if not sha or sha == "unknown":
        return "unknown"
    return sha[:7]


@log_phase("ci_wait")
def _poll_for_ci_completion(
    ci_manager: CIResultsManager,
    branch: str,
    expected_sha: str | None = None,
    log_level: int = logging.INFO,
) -> tuple[CIStatusData | None, bool]:
    """Poll for CI run completion.

    Args:
        ci_manager: CIResultsManager instance
        branch: Branch name to check
        expected_sha: Commit the caller just pushed. ``get_latest_ci_status``
            answers "the newest run on this branch", which for the first
            seconds after a push is still the *previous* commit's run — reading
            its green conclusion would declare a commit CI never saw green. When
            given, a run for any other commit counts as "no run yet" and polling
            continues. Both "no run" and "run for another commit" share one
            budget, ``CI_EXPECTED_SHA_MAX_POLL_ATTEMPTS``, rather than the full
            poll cap, since the run-registration gap is seconds and a run that
            never appears for this commit would otherwise stall the caller for
            the whole cap. Omit it (the default) to accept
            whichever run is newest, as callers that did not just push should.
        log_level: Level of the result lines (``CI_PASSED``, ``CI_TIMEOUT``,
            ``CI_NOT_CONFIGURED``, ``CI_API_ERROR``, the conclusion line).
            Debug lines and the polling heartbeat keep their own levels.

    Returns:
        Tuple of (ci_status dict or None, success bool).
        success=True means CI passed, success=False means CI failed or needs fixing.
        If ci_status is None and success is True, it means graceful exit (no CI found).
    """
    poll_start_time = time.time()
    heartbeat_iteration_interval = 8  # ~2min at 15s intervals
    # Attempts spent seeing no run, or a run for some *other* commit, while
    # waiting on expected_sha; bounded separately from the overall cap (see
    # CI_EXPECTED_SHA_MAX_POLL_ATTEMPTS). Lookup-failed reads never count.
    expected_sha_attempts = 0
    # Consecutive swallowed-lookup-failure reads (mcp-workspace#318's
    # `lookup_failed` flag); bounded separately too (see
    # CI_LOOKUP_FAILED_MAX_POLL_ATTEMPTS). Resets on any other kind of read.
    lookup_failed_attempts = 0

    for poll_attempt in range(CI_MAX_POLL_ATTEMPTS):
        try:
            ci_status = ci_manager.get_latest_ci_status(branch)
        except Exception as e:
            logger.log(
                log_level,
                "CI_API_ERROR: Could not retrieve CI status - skipping CI check "
                f"({_classify_ci_exception(e)})",
            )
            return None, True  # Graceful exit on API errors

        run_info = ci_status.get("run", {})
        lookup_failed = bool(ci_status.get("lookup_failed"))

        if lookup_failed:
            lookup_failed_attempts += 1
        else:
            lookup_failed_attempts = 0

        elapsed = time.time() - poll_start_time
        elapsed_min, elapsed_sec = divmod(int(elapsed), 60)

        observed_sha = run_info.get("commit_sha")
        # A run that reports no SHA cannot be correlated, so it is accepted
        # rather than blocking the poll until the cap.
        is_other_commit = (
            expected_sha is not None
            and observed_sha is not None
            and observed_sha != expected_sha
        )

        no_run = len(run_info) == 0
        waiting_on_expected = (
            not lookup_failed
            and expected_sha is not None
            and (no_run or is_other_commit)
        )

        if waiting_on_expected:
            expected_sha_attempts += 1

        if lookup_failed or no_run or is_other_commit:
            if lookup_failed:
                budget_spent = (
                    lookup_failed_attempts >= CI_LOOKUP_FAILED_MAX_POLL_ATTEMPTS
                )
            elif waiting_on_expected:
                budget_spent = (
                    expected_sha_attempts >= CI_EXPECTED_SHA_MAX_POLL_ATTEMPTS
                )
            else:
                budget_spent = False

            if poll_attempt < CI_MAX_POLL_ATTEMPTS - 1 and not budget_spent:
                waiting_for = (
                    "GitHub lookup failed for the latest CI run"
                    if lookup_failed
                    else (
                        f"Latest CI run is for {_short_sha(observed_sha or 'unknown')}, "
                        f"waiting for {_short_sha(expected_sha or 'unknown')}"
                        if is_other_commit
                        else "No CI run found yet"
                    )
                )
                logger.debug(
                    f"{waiting_for} (attempt {poll_attempt + 1}/{CI_MAX_POLL_ATTEMPTS}, "
                    f"elapsed: {elapsed_min}m {elapsed_sec}s)"
                )
                time.sleep(CI_POLL_INTERVAL_SECONDS)
                continue
            if lookup_failed:
                logger.log(
                    log_level,
                    "CI_API_ERROR: GitHub lookup failed %d consecutive time(s) - "
                    "skipping CI check",
                    lookup_failed_attempts,
                )
            elif is_other_commit:
                logger.log(
                    log_level,
                    "CI_TIMEOUT: No CI run appeared for %s after %d attempts "
                    "- skipping CI check",
                    _short_sha(expected_sha or "unknown"),
                    expected_sha_attempts,
                )
            else:
                logger.log(
                    log_level,
                    "CI_NOT_CONFIGURED: No workflow runs found - skipping CI check",
                )
            return None, True  # Graceful exit

        run_status = run_info.get("status")
        run_conclusion = run_info.get("conclusion")

        if run_status == "completed":
            run_ids = run_info.get("run_ids", [])
            run_sha = run_info.get("commit_sha") or "unknown"
            logger.debug(f"CI run {run_ids} completed (sha: {_short_sha(run_sha)})")

            if run_conclusion == "success":
                logger.log(
                    log_level,
                    f"CI_PASSED: Pipeline succeeded (sha: {_short_sha(run_sha)})",
                )
                return ci_status, True
            logger.log(
                log_level,
                f"CI run completed with conclusion: {run_conclusion} (sha: {_short_sha(run_sha)})",
            )
            return ci_status, False  # Needs fixing

        logger.debug(
            f"CI run in progress (status: {run_status}, "
            f"attempt {poll_attempt + 1}/{CI_MAX_POLL_ATTEMPTS}, "
            f"elapsed: {elapsed_min}m {elapsed_sec}s)"
        )

        if (poll_attempt + 1) % heartbeat_iteration_interval == 0:
            logger.info(
                "CI polling heartbeat: waiting for CI completion "
                "(attempt %d/%d, elapsed: %dm %ds)",
                poll_attempt + 1,
                CI_MAX_POLL_ATTEMPTS,
                elapsed_min,
                elapsed_sec,
            )

        time.sleep(CI_POLL_INTERVAL_SECONDS)

    logger.log(
        log_level, "CI_TIMEOUT: No completed run after polling - skipping CI check"
    )
    return None, True  # Graceful exit after max polling


def _wait_for_new_ci_run(
    ci_manager: CIResultsManager, branch: str, previous_run_ids: set[int]
) -> tuple[CIStatusData | None, bool]:
    """Wait for a new CI run to start after pushing changes.

    Args:
        ci_manager: CIResultsManager instance
        branch: Branch name to check
        previous_run_ids: Set of run IDs to compare against

    Returns:
        Tuple of (new ci_status or None, new_run_detected bool)
    """
    logger.info("Waiting for new CI run to start...")

    for attempt in range(CI_NEW_RUN_MAX_POLL_ATTEMPTS):
        time.sleep(CI_NEW_RUN_POLL_INTERVAL_SECONDS)

        try:
            new_status = ci_manager.get_latest_ci_status(branch)
        except Exception as e:
            logger.log(
                OUTPUT,
                "CI_API_ERROR: Could not retrieve CI status while waiting for "
                f"a new run - skipping CI check ({_classify_ci_exception(e)})",
            )
            return None, False

        new_run_ids = set(new_status.get("run", {}).get("run_ids", []))

        if new_run_ids and not new_run_ids.issubset(previous_run_ids):
            new_sha = new_status.get("run", {}).get("commit_sha") or "unknown"
            logger.info(
                f"New CI run detected: {new_run_ids} (sha: {_short_sha(new_sha)})"
            )
            return new_status, True

        logger.debug(
            f"Waiting for new CI run (attempt {attempt + 1}/{CI_NEW_RUN_MAX_POLL_ATTEMPTS})"
        )

    logger.warning("No new CI run detected after 30s")
    return None, False
