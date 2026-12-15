"""Shared notice steps: post an issue comment and let the run continue.

Notice steps are for workflows run by
:func:`~mcp_coder.workflow_utils.runtime.run_workflow`; they never raise
``WorkflowAbort`` and never change labels.
"""

from mcp_coder.workflow_steps.rebase import BRANCH_MOVED_NEXT_STEP, BRANCH_MOVED_REASON
from mcp_coder.workflow_utils.failure_handling import (
    build_failure_comment,
    post_issue_comment,
)
from mcp_coder.workflow_utils.runtime import RunContext

__all__ = ["post_branch_moved_notice"]


def post_branch_moved_notice(
    run: RunContext, *, issue_number: int | None, stage: str, llm_detail: str | None
) -> None:
    """Post the "Failed" comment for a rebase stopped by a moved branch.

    The run continues: the comment tells the user the branch was left as it
    was, while the workflow carries on with the PR's settled state.

    Args:
        run: The run context; its definition gives the comment title.
        issue_number: Issue to comment on; ``None`` posts nothing.
        stage: Stage shown in the comment.
        llm_detail: Detail of the LLM rebase; ``None`` drops the field.
    """
    if not run.post_issue_comments or issue_number is None:
        return
    body = build_failure_comment(
        run.project_dir,
        title=run.definition.display_name,
        kind="Failed",
        fields=[
            ("Stage", stage),
            ("Reason", BRANCH_MOVED_REASON),
            ("LLM rebase", llm_detail),
            ("Next step", BRANCH_MOVED_NEXT_STEP),
        ],
    )
    post_issue_comment(run.project_dir, issue_number, body)
