"""Rebase workflow step: public interface of the rebase package.

Re-exports only. Callers import from here; tests patch the defining module
(e.g. ``mcp_coder.workflow_steps.rebase.git_only.<name>``), never a name
through this package.
"""

from .engine import RESTORE_FAILED_NOTE, run_llm_rebase
from .fallback import rebase_with_llm_fallback
from .git_only import (
    BRANCH_MOVED_NEXT_STEP,
    BRANCH_MOVED_REASON,
    PLAIN_REASONS,
    WARN_REASONS,
    LlmRebaseStats,
    RebaseOutcome,
    RebaseReason,
    attempt_rebase_and_push,
    comment_reason,
    plain_reason,
    poll_mergeable_state,
    rebase_and_push_or_reset,
    rebase_outcome_line,
)
from .permissions import rebase_settings_file

__all__ = [
    "BRANCH_MOVED_NEXT_STEP",
    "BRANCH_MOVED_REASON",
    "PLAIN_REASONS",
    "RESTORE_FAILED_NOTE",
    "WARN_REASONS",
    "LlmRebaseStats",
    "RebaseOutcome",
    "RebaseReason",
    "attempt_rebase_and_push",
    "comment_reason",
    "plain_reason",
    "poll_mergeable_state",
    "rebase_and_push_or_reset",
    "rebase_outcome_line",
    "rebase_settings_file",
    "rebase_with_llm_fallback",
    "run_llm_rebase",
]
