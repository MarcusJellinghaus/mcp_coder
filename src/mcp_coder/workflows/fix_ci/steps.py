"""Steps of the fix_ci workflow."""

import logging

from mcp_coder.llm.interface import LLMAuthError, LLMTimeoutError
from mcp_coder.llm.providers.claude.claude_code_cli import McpServersUnavailableError
from mcp_coder.workflow_steps.ci import check_and_fix_ci
from mcp_coder.workflow_steps.commit import BRANCH_MOVED_NEXT_STEP, PushRejectedError
from mcp_coder.workflow_utils.failure_handling import (
    WorkflowAbort,
    exception_summary,
    llm_failure_reason,
)
from mcp_coder.workflow_utils.phase_log import log_phase
from mcp_coder.workflow_utils.runtime import RunContext

logger = logging.getLogger(__name__)


def fix_ci_until_green(
    run: RunContext, branch: str
) -> tuple[bool, WorkflowAbort | None]:
    """Run the CI auto-fix loop on ``branch`` inside the ``ci_fix_flow`` phase.

    A typed LLM failure is returned, not raised, so the script can refresh the
    PR description for commits pushed before it and then raise the abort. A
    rejected push is raised at once: local HEAD then holds a commit the remote
    does not have, so there is nothing to refresh.

    Args:
        run: The run context.
        branch: The PR's head branch.

    Returns:
        ``(True, None)`` when CI is green, ``(False, None)`` when the fix
        attempts ran out, ``(False, abort)`` on an LLM auth, timeout or MCP
        failure.

    Raises:
        WorkflowAbort: ``branch_moved`` when the remote rejected the fix push.
    """
    try:
        with log_phase("ci_fix_flow") as phase:
            ok = check_and_fix_ci(
                run.project_dir, branch, run.provider, run.mcp_config, run.settings_file
            )
            if not ok:
                phase.fail()
        return ok, None
    except (LLMAuthError, LLMTimeoutError, McpServersUnavailableError) as exc:
        reason = llm_failure_reason(exc) or "general"
        message = exception_summary(exc) if reason == "auth" else str(exc)
        return False, WorkflowAbort(reason, "CI pipeline analysis", message)
    except PushRejectedError as exc:
        raise WorkflowAbort(
            "branch_moved",
            "CI pipeline fix",
            str(exc),
            fields=(
                (
                    "Next step",
                    f"{BRANCH_MOVED_NEXT_STEP} "
                    "Then set `status-10:pr-created` so CI is re-detected.",
                ),
            ),
        ) from exc
