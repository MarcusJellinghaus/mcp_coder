"""The create_plan workflow script and its entry point.

The script holds step order and business decisions only; its steps
(:mod:`.steps`) do the work and the workflow runtime reports the outcome.
"""

import logging
import time
from pathlib import Path

from mcp_coder.workflow_utils.runtime import RunContext, run_workflow

from .definition import CREATE_PLAN
from .steps import (
    checkout_issue_branch,
    commit_and_push,
    create_pr_info,
    plan_with_llm,
    require_clean_tree,
    require_formatter_config,
    require_issue,
    require_plan_files,
)

logger = logging.getLogger(__name__)


def create_plan(run: RunContext) -> None:
    """Create an implementation plan for the run's issue and push it.

    Args:
        run: The run context.

    Raises:
        WorkflowAbort: From the step that failed.
    """  # noqa: DOC502 - raised by the steps
    require_clean_tree(run)
    issue = require_issue(run)
    checkout_issue_branch(run, issue)
    # After the checkout: the plan branch may start from a base with a different
    # formatter config. Before pr_info/: a failure here leaves no pr_info/ behind.
    require_formatter_config(run)
    create_pr_info(run)
    plan_with_llm(run, issue)
    require_plan_files(run)
    commit_and_push(run, f"add plan for issue #{run.issue_number}")


def run_create_plan_workflow(
    issue_number: int,
    project_dir: Path,
    provider: str,
    mcp_config: str | None = None,
    settings_file: str | None = None,
    update_issue_labels: bool = False,
    post_issue_comments: bool = False,
) -> int:
    """Create an implementation plan for a GitHub issue.

    Args:
        issue_number: GitHub issue number to create plan for
        project_dir: Path to the project directory
        provider: LLM provider (e.g., 'claude')
        mcp_config: Optional path to MCP configuration file
        settings_file: Optional path to .claude/settings.local.json; forwarded to prompt_llm.
        update_issue_labels: If True, update GitHub issue labels on success
            and failure
        post_issue_comments: If True, post failure comments on the issue when
            the workflow fails

    Returns:
        int: Exit code (0 for success, 1 for error)
    """
    # Logging is set up and project_dir resolved and validated by the CLI layer.
    start_time = time.time()

    logger.info(f"Starting create plan workflow for project: {project_dir}")
    logger.info(f"GitHub issue number: {issue_number}")
    logger.info(f"LLM provider: {provider}")

    run = RunContext(
        project_dir=project_dir,
        issue_number=issue_number,
        provider=provider,
        mcp_config=mcp_config,
        settings_file=settings_file,
        update_issue_labels=update_issue_labels,
        post_issue_comments=post_issue_comments,
        start_time=start_time,
        definition=CREATE_PLAN,
    )
    return run_workflow(run, create_plan)
