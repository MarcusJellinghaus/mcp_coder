"""Shared patch targets, test values and patching for the fix_conflict core tests."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

from mcp_coder.workflow_steps.rebase import RebaseOutcome

STEPS = "mcp_coder.workflows.fix_conflict.steps"
BRANCH_LOOKUP = "mcp_coder.workflow_steps.branch.get_current_branch_name"
POST_COMMENT = "mcp_coder.workflow_steps.notices.post_issue_comment"
APPLY_FINAL_LABEL = "mcp_coder.workflow_utils.runtime.apply_final_label"
MERGE_FINISH = "mcp_coder.workflow_steps.merge_finish"
_REBASE_MODULE = "mcp_coder.workflow_steps.rebase.git_only"
_HANDLE_FAILURE = "mcp_coder.workflow_utils.failure_handling.handle_workflow_failure"
_BRANCH_HEAD = "mcp_coder.workflow_utils.failure_handling._branch_head"
PROJECT_DIR = Path("/fake/project")
BRANCH_NAME = "123-fix-something"
PROVIDER = "claude"
_OK_OUTCOME = RebaseOutcome("ok", "main", "abc1234")
_BRANCH_MOVED_OUTCOME = RebaseOutcome("branch_moved", "main", "abc1234")
_SHA_PRE = "a" * 40
_SHA_POST = "b" * 40
_SHA_POST2 = "c" * 40
_SHA_REMOTE = "d" * 40
_NO_PR: list[list[dict[str, Any]]] = [[]] * 6
_SECOND_ROUND = (
    "PR still conflicting after the push; the base branch moved during the run "
    "- starting a second rebase round"
)


@dataclass
class _Mocks:
    rebase: MagicMock
    handle: MagicMock
    label: MagicMock
    sleep: MagicMock
    post: MagicMock
    merged_cls: MagicMock
    lookup: MagicMock
    merged_label: MagicMock
    remote: MagicMock


@contextmanager
def _patched(
    mergeable_states: list[list[dict[str, Any]]],
    outcome: RebaseOutcome = _OK_OUTCOME,
    branch: str | None = BRANCH_NAME,
    outcomes: list[RebaseOutcome] | None = None,
    heads: list[str | None] | None = None,
) -> Iterator[_Mocks]:
    """Patch every external dependency used by run_fix_conflict_workflow.

    ``mergeable_states`` is the sequence of ``find_pull_request_by_head``
    return values, one per poll attempt. ``outcome`` is every rebase round's
    return value; ``outcomes``, when given, is one value per round instead.
    ``heads`` is the sequence of HEAD SHAs ``head_sha`` reads (default:
    ``_SHA_PRE`` then ``_SHA_POST`` on every later read).
    ``handle`` receives both deliberate failures (category
    ``pr_merge_conflict``) and crashes (``merge_conflict_failed``).
    ``lookup`` is the merged-PR lookup (finds nothing by default),
    ``merged_label`` the ``merged`` label write, ``remote`` the
    ``origin/<branch>`` SHA read (None by default).
    """
    pr_manager = MagicMock()
    pr_manager.find_pull_request_by_head.side_effect = mergeable_states
    merged_manager = MagicMock()
    merged_manager.find_merged_pr_by_head_sha.return_value = None
    rebase_kwargs: dict[str, Any] = (
        {"side_effect": outcomes} if outcomes is not None else {"return_value": outcome}
    )
    head_values = iter(heads if heads is not None else [_SHA_PRE])
    with (
        patch(BRANCH_LOOKUP, return_value=branch),
        patch(f"{STEPS}.rebase_with_llm_fallback", **rebase_kwargs) as rebase,
        patch(f"{_REBASE_MODULE}.PullRequestManager", return_value=pr_manager),
        patch(f"{STEPS}.PullRequestManager", return_value=merged_manager) as merged,
        patch(f"{STEPS}.get_remote_branch_commit_sha", return_value=None) as remote,
        patch(f"{STEPS}.apply_final_label", return_value=0) as merged_label,
        patch(
            f"{STEPS}.get_latest_commit_sha",
            side_effect=lambda _dir: next(
                head_values, None if heads is not None else _SHA_POST
            ),
        ),
        patch(_HANDLE_FAILURE) as handle,
        patch(APPLY_FINAL_LABEL, return_value=0) as label,
        patch(f"{_REBASE_MODULE}.time.sleep") as sleep,
        patch(_BRANCH_HEAD, return_value=(BRANCH_NAME, "abc1234")),
        patch(POST_COMMENT) as post,
    ):
        yield _Mocks(
            rebase=rebase,
            handle=handle,
            label=label,
            sleep=sleep,
            post=post,
            merged_cls=merged,
            lookup=merged_manager.find_merged_pr_by_head_sha,
            merged_label=merged_label,
            remote=remote,
        )
