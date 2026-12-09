"""CI check-and-fix workflow step.

Monitors the CI pipeline, analyses failures, and attempts automated fixes,
looping until CI passes or the fix budget is exhausted. Moved here from
``implement/ci_operations.py`` so multiple workflows can share it. The three
prompt-header / session-dir parameters default to ``implement``'s current
literals, so ``implement``'s call site is byte-identical while an automated
review workflow can override them per review round.
"""

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mcp_coder.checks.branch_status import get_failed_jobs_summary
from mcp_coder.constants import PROMPTS_FILE_PATH
from mcp_coder.llm.env import prepare_llm_environment
from mcp_coder.llm.interface import LLMAuthError, LLMTimeoutError, prompt_llm
from mcp_coder.llm.providers.claude.claude_code_cli import McpServersUnavailableError
from mcp_coder.llm.storage.session_storage import store_session
from mcp_coder.mcp_workspace_git import get_latest_commit_sha
from mcp_coder.mcp_workspace_github import CIResultsManager, CIStatusData
from mcp_coder.prompt_manager import get_prompt, get_prompt_with_substitutions
from mcp_coder.utils.git_utils import get_branch_name_for_logging
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.utils.prompt_slots import fill_prompt, resolve_prompt_slots
from mcp_coder.utils.toolkit_runner import bash_grants_of, llm_permissions
from mcp_coder.workflow_steps.commit import (
    commit_changes,
    push_changes,
    run_formatters,
)
from mcp_coder.workflow_utils.phase_log import log_phase

from .ci_fix_helpers import (
    CIFixState,
    _read_problem_description,
    discard_if_no_change,
    read_head,
)
from .ci_polling import _poll_for_ci_completion, _short_sha, _wait_for_new_ci_run
from .constants import (
    CI_MAX_FIX_ATTEMPTS,
    LLM_CI_ANALYSIS_TIMEOUT_SECONDS,
    LLM_INACTIVITY_TIMEOUT_SECONDS,
    PR_INFO_DIR,
)

# Setup logger
logger = logging.getLogger(__name__)


@dataclass
class CIFixConfig:
    """Configuration for CI fix operations."""

    project_dir: Path
    provider: str
    env_vars: dict[str, str]
    mcp_config: str | None
    settings_file: str | None = None
    analysis_prompt_header: str = "CI Failure Analysis Prompt"
    fix_prompt_header: str = "CI Fix Prompt"
    session_dir_name: str = "implement_sessions"


def _run_ci_analysis(
    config: CIFixConfig,
    failed_summary: dict[str, Any],
    fix_attempt: int,
    branch_name: str | None = None,
) -> str | None:
    """Run CI failure analysis and return problem description.

    Args:
        config: CI fix configuration
        failed_summary: Summary of failed jobs from _get_failed_jobs_summary()
        fix_attempt: Current fix attempt number (0-indexed)
        branch_name: Optional git branch name for session logging

    Returns:
        Problem description string, or None on soft failure

    Raises:
        LLMAuthError: If the analysis LLM call fails authentication.
        LLMTimeoutError: If the analysis LLM call hits its inactivity timeout.
        McpServersUnavailableError: If a required MCP server is unavailable.
            All three propagate for check_and_fix_ci's caller to categorize.
    """
    other_jobs = failed_summary["other_failed_jobs"]
    other_jobs_str = ", ".join(other_jobs) if other_jobs else "none"

    # Load analysis prompt with substitutions
    try:
        analysis_prompt = get_prompt_with_substitutions(
            str(PROMPTS_FILE_PATH),
            config.analysis_prompt_header,
            {
                "job_name": failed_summary["job_name"],
                "step_name": failed_summary["step_name"],
                "other_failed_jobs": other_jobs_str,
                "log_excerpt": failed_summary["log_excerpt"],
            },
        )
    except Exception as e:
        logger.error(f"Failed to load CI analysis prompt: {e}")
        return None

    # Call LLM with analysis prompt
    try:
        logger.info("Calling LLM for CI failure analysis...")
        llm_response = prompt_llm(
            analysis_prompt,
            provider=config.provider,
            # Pure-LLM site (CI-analysis, no MCP tools): 300s inactivity budget.
            timeout=LLM_CI_ANALYSIS_TIMEOUT_SECONDS,
            env_vars=config.env_vars,
            project_dir=str(config.project_dir),
            mcp_config=config.mcp_config,
            settings_file=config.settings_file,
            branch_name=branch_name,
            step_name=f"ci_analysis_{fix_attempt + 1}",
        )
        analysis_response = llm_response["text"]
    except (LLMAuthError, LLMTimeoutError, McpServersUnavailableError):
        # The typed LLM failures propagate for the caller to categorize (Decision 9).
        raise
    except Exception as e:
        logger.warning(f"LLM analysis failed: {e}")
        return None

    try:
        store_session(
            llm_response,
            analysis_prompt,
            store_path=str(config.project_dir / ".mcp-coder" / config.session_dir_name),
            step_name=f"ci_analysis_{fix_attempt + 1}",
            branch_name=branch_name,
        )
    except Exception as e:
        logger.warning("Failed to store CI analysis session: %s", e)

    # Handle empty response (retry once)
    if not analysis_response or not analysis_response.strip():
        logger.warning("LLM returned empty analysis response")
        return None

    # Read problem description from temp file or use response
    temp_file = config.project_dir / PR_INFO_DIR / ".ci_problem_description.md"
    problem_description = _read_problem_description(temp_file, analysis_response)

    if not problem_description:
        logger.warning("No problem description available")
        return None

    return problem_description


def _run_ci_fix(
    config: CIFixConfig,
    problem_description: str,
    fix_attempt: int,
    branch_name: str | None = None,
    *,
    state: CIFixState | None = None,
) -> bool:
    """Attempt to fix CI failure. Returns True if push succeeded.

    Args:
        config: CI fix configuration
        problem_description: Description of the problem from analysis phase
        fix_attempt: Current fix attempt number (0-indexed)
        branch_name: Optional git branch name for session logging
        state: Per-run state of the fix loop, shared across attempts

    Returns:
        True if fix was successfully committed and pushed, False otherwise

    Raises:
        LLMAuthError: If the fix LLM call fails authentication.
    """
    # Load fix prompt with problem_description and the toolkit's slots
    try:
        # Least privilege: a CI fix is held to the implement_final checks
        bash_grants = bash_grants_of(
            llm_permissions(config.project_dir, config.provider, "implement_final")
        )
        template = get_prompt(str(PROMPTS_FILE_PATH), config.fix_prompt_header)
        fix_prompt = fill_prompt(
            template,
            {"problem_description": problem_description},
            resolve_prompt_slots(
                template, config.project_dir, config.provider, bash_grants
            ),
        )
    except Exception as e:
        logger.error(f"Failed to load CI fix prompt: {e}")
        return False

    # Per attempt: a per-run baseline would read an earlier attempt's commit as a change
    head_before = read_head(config.project_dir)

    # Call LLM with fix prompt
    try:
        logger.info("Calling LLM to fix CI issues...")
        llm_response = prompt_llm(
            fix_prompt,
            provider=config.provider,
            # Tool-using site (CI-fix): inactivity budget, not wall-clock.
            timeout=LLM_INACTIVITY_TIMEOUT_SECONDS,
            env_vars=config.env_vars,
            project_dir=str(config.project_dir),
            mcp_config=config.mcp_config,
            settings_file=config.settings_file,
            branch_name=branch_name,
            bash_grants=bash_grants,
            step_name=f"ci_fix_{fix_attempt + 1}",
        )
        fix_response = llm_response["text"]
    except LLMAuthError:
        raise  # Auth is never transient: the one exception to Decision 10
    except Exception as e:
        # Decision 10: absorb every other failure (timeout/MCP included) into one
        # failed attempt; exhaustion becomes ci_fix_needed.
        logger.warning(f"LLM fix failed: {e}")
        return False

    try:
        store_session(
            llm_response,
            fix_prompt,
            store_path=str(config.project_dir / ".mcp-coder" / config.session_dir_name),
            step_name=f"ci_fix_{fix_attempt + 1}",
            branch_name=branch_name,
        )
    except Exception as e:
        logger.warning("Failed to store CI fix session: %s", e)

    # Handle empty response
    if not fix_response or not fix_response.strip():
        logger.warning("LLM returned empty fix response")
        return False

    # Run formatters (non-critical, continue even if fails)
    run_formatters(config.project_dir)

    if discard_if_no_change(config.project_dir, head_before):
        if not (state and state.push_pending):
            logger.warning("CI fix produced no changes")
            return False
        logger.info("CI fix produced no changes; retrying the earlier failed push")
    # Commit changes (same session params as the fix-phase LLM call)
    elif not commit_changes(
        config.project_dir,
        config.provider,
        mcp_config=config.mcp_config,
        settings_file=config.settings_file,
    ):
        logger.warning("Failed to commit CI fix changes")
        return False

    # Push changes
    if not push_changes(config.project_dir, raise_on_rejected=True):
        if state:
            state.push_pending = True
        logger.error("Git push failed during CI fix")
        return False

    if state:
        state.push_pending = False
    return True


def _run_ci_analysis_and_fix(
    config: CIFixConfig,
    ci_status: CIStatusData,
    ci_manager: CIResultsManager,
    fix_attempt: int,
    *,
    state: CIFixState | None = None,
) -> tuple[bool, bool | None]:
    """Run CI failure analysis and attempt a fix.

    Args:
        config: CI fix configuration
        ci_status: Current CI status dict
        ci_manager: CIResultsManager instance
        fix_attempt: Current fix attempt number (0-indexed)
        state: Per-run state of the fix loop, shared across attempts

    Returns:
        Tuple of (should_continue, return_value):
        - should_continue: True if should continue to next fix attempt
        - return_value: None to continue loop, True for success (exit 0), False for failure (exit 1)
    """
    jobs = ci_status.get("jobs", [])

    failed_jobs = [j for j in jobs if j.get("conclusion") == "failure"]
    failed_run_ids = list(
        dict.fromkeys(j["run_id"] for j in failed_jobs if j.get("run_id"))
    )
    logs: dict[str, str] = {}
    for rid in failed_run_ids[:3]:
        try:
            logs.update(ci_manager.get_run_logs(rid))
        except Exception as e:
            logger.warning(f"Failed to get logs for run {rid}: {e}")

    failed_summary = get_failed_jobs_summary(jobs, logs)

    if not failed_summary["job_name"]:
        logger.warning("No failed jobs found in CI status")
        return False, True  # Graceful exit (success)

    branch_name = get_branch_name_for_logging(config.project_dir)

    # Run analysis phase
    problem_description = _run_ci_analysis(
        config, failed_summary, fix_attempt, branch_name
    )

    if not problem_description:
        logger.warning("CI analysis produced no problem description")
        return True, None  # Consumes this attempt

    # Run fix phase
    fix_succeeded = _run_ci_fix(
        config, problem_description, fix_attempt, branch_name, state=state
    )

    if not fix_succeeded:
        return True, None  # Continue to next attempt

    return False, None  # Successfully pushed, proceed to wait for new run


def check_and_fix_ci(
    project_dir: Path,
    branch: str,
    provider: str,
    mcp_config: str | None = None,
    settings_file: str | None = None,
    *,
    analysis_prompt_header: str = "CI Failure Analysis Prompt",
    fix_prompt_header: str = "CI Fix Prompt",
    session_dir_name: str = "implement_sessions",
    expected_sha: str | None = None,
    max_fix_attempts: int = CI_MAX_FIX_ATTEMPTS,
) -> bool:
    """Check CI status after finalisation and attempt fixes if needed.

    Args:
        project_dir: Path to the project directory
        branch: Branch name to check CI for
        provider: LLM provider (e.g., 'claude')
        mcp_config: Optional path to MCP configuration file
        settings_file: Optional path to .claude/settings.local.json; forwarded to prompt_llm.
        analysis_prompt_header: Prompt header used for the CI failure analysis
            phase. Defaults to implement's "CI Failure Analysis Prompt"; an
            automated review workflow overrides it per review round.
        fix_prompt_header: Prompt header used for the CI fix phase. Defaults to
            implement's "CI Fix Prompt".
        session_dir_name: Sub-directory under ``.mcp-coder`` where analysis/fix
            sessions are stored. Defaults to implement's "implement_sessions".
        expected_sha: Commit the caller just pushed, if any. Gates the *initial*
            poll so the previous commit's completed run cannot be read as this
            one's result (see :func:`_poll_for_ci_completion`). The fix loop's
            own pushes are tracked by run id instead, via
            :func:`_wait_for_new_ci_run`, so this applies to the first poll only.
        max_fix_attempts: Upper bound on fix attempts. Defaults to
            CI_MAX_FIX_ATTEMPTS. Not validated; callers pass a value >= 1.

    Returns:
        True if CI passes or on API errors (exit 0 scenarios)
        False if max_fix_attempts fix attempts are exhausted (exit 1 scenario)

    Raises:
        LLMAuthError: If an analysis- or fix-phase LLM call fails authentication.
        LLMTimeoutError: If the analysis-phase LLM call hits its inactivity
            timeout. Fix-phase occurrences are absorbed (Decision 10).
        McpServersUnavailableError: If a required MCP server is unavailable
            during the analysis-phase LLM call. Fix-phase ones are absorbed.
        FormatterConfigError: From run_formatters on invalid formatter config.
        PushRejectedError: If the remote rejects a fix attempt's push because
            the branch moved. Nothing here catches it, so the loop stops at once.
    """
    logger.info("Starting CI check and fix process...")

    # Log latest local commit SHA for debugging
    try:
        local_sha = get_latest_commit_sha(project_dir)
        if local_sha:
            logger.debug(f"Latest local commit SHA: {_short_sha(local_sha)}")
    except Exception as e:
        logger.debug(f"Could not get local commit SHA: {e}")

    # Initialize CI Results Manager
    try:
        ci_manager = CIResultsManager(project_dir)
    except Exception as e:
        logger.log(
            OUTPUT,
            f"CI_API_ERROR: Could not retrieve CI status - skipping CI check ({e})",
        )
        return True  # Graceful exit on API errors

    # Phase 1: Poll for CI completion
    logger.info("Polling for CI completion...")
    ci_status, ci_passed = _poll_for_ci_completion(
        ci_manager, branch, expected_sha, log_level=OUTPUT
    )

    if ci_status is None or ci_passed:
        return True  # Graceful exit or CI passed

    # Store failed run IDs for comparison after fixes
    failed_run_ids = set(ci_status.get("run", {}).get("run_ids", []))

    # Phase 2: Fix loop (bounded by max_fix_attempts)
    env_vars = prepare_llm_environment(project_dir)

    # Create config for CI fix operations
    config = CIFixConfig(
        project_dir=project_dir,
        provider=provider,
        env_vars=env_vars,
        mcp_config=mcp_config,
        settings_file=settings_file,
        analysis_prompt_header=analysis_prompt_header,
        fix_prompt_header=fix_prompt_header,
        session_dir_name=session_dir_name,
    )

    state = CIFixState()

    for fix_attempt in range(max_fix_attempts):
        with log_phase("ci_fix", step=fix_attempt + 1):
            run_sha = ci_status.get("run", {}).get("commit_sha") or "unknown"
            logger.log(
                OUTPUT,
                f"CI fix attempt {fix_attempt + 1}/{max_fix_attempts} (sha: {_short_sha(run_sha)})",
            )

            should_continue, return_value = _run_ci_analysis_and_fix(
                config,
                ci_status,
                ci_manager,
                fix_attempt,
                state=state,
            )

            if return_value is not None:
                return return_value
            if should_continue:
                continue

            # Successfully pushed, wait for new CI run
            new_status, new_run_detected = _wait_for_new_ci_run(
                ci_manager, branch, failed_run_ids
            )

            if not new_run_detected:
                return True  # Graceful exit per Decision 17

            # Wait for new CI run to complete
            logger.info("Waiting for new CI run to complete...")
            new_status, ci_passed = _poll_for_ci_completion(
                ci_manager, branch, log_level=OUTPUT
            )

            if new_status is None or ci_passed:
                return True  # CI passed or graceful exit

            # CI still failing, update for next attempt
            ci_status = new_status
            failed_run_ids = set(ci_status.get("run", {}).get("run_ids", []))

    # Max fix attempts exhausted
    final_sha = ci_status.get("run", {}).get("commit_sha") or "unknown"
    logger.error(
        f"CI still failing after {max_fix_attempts} fix attempts (sha: {_short_sha(final_sha)})"
    )
    return False
