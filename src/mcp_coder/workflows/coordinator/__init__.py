"""Coordinator: issue eligibility, workflow dispatch and the dispatch cycle."""

from .command_templates import (
    CREATE_PLAN_COMMAND_TEMPLATE,
    CREATE_PLAN_COMMAND_WINDOWS,
    CREATE_PR_COMMAND_TEMPLATE,
    CREATE_PR_COMMAND_WINDOWS,
    DEFAULT_TEST_COMMAND,
    DEFAULT_TEST_COMMAND_WINDOWS,
    FIX_CI_COMMAND_TEMPLATE,
    FIX_CI_COMMAND_WINDOWS,
    FIX_CONFLICT_COMMAND_TEMPLATE,
    FIX_CONFLICT_COMMAND_WINDOWS,
    IMPLEMENT_COMMAND_TEMPLATE,
    IMPLEMENT_COMMAND_WINDOWS,
    PRIORITY_ORDER,
    REVIEW_IMPLEMENTATION_COMMAND_TEMPLATE,
    REVIEW_IMPLEMENTATION_COMMAND_WINDOWS,
    REVIEW_PLAN_COMMAND_TEMPLATE,
    REVIEW_PLAN_COMMAND_WINDOWS,
    TEST_COMMAND_TEMPLATES,
    WORKFLOW_TEMPLATES,
)
from .core import DispatchResult, dispatch_workflow, get_eligible_issues, stage_index
from .cycle import DispatchCycleResult, DispatchRecord, run_dispatch_cycle
from .dispatch_lock import LockHolder
from .workflow_constants import WORKFLOW_MAPPING

__all__ = [
    # Business logic
    "DispatchCycleResult",
    "DispatchRecord",
    "LockHolder",
    "run_dispatch_cycle",
    "DispatchResult",
    "dispatch_workflow",
    "get_eligible_issues",
    "stage_index",
    # Constants and templates
    "DEFAULT_TEST_COMMAND",
    "DEFAULT_TEST_COMMAND_WINDOWS",
    "CREATE_PLAN_COMMAND_WINDOWS",
    "IMPLEMENT_COMMAND_WINDOWS",
    "CREATE_PR_COMMAND_WINDOWS",
    "TEST_COMMAND_TEMPLATES",
    "CREATE_PLAN_COMMAND_TEMPLATE",
    "IMPLEMENT_COMMAND_TEMPLATE",
    "CREATE_PR_COMMAND_TEMPLATE",
    "REVIEW_PLAN_COMMAND_TEMPLATE",
    "REVIEW_PLAN_COMMAND_WINDOWS",
    "REVIEW_IMPLEMENTATION_COMMAND_TEMPLATE",
    "REVIEW_IMPLEMENTATION_COMMAND_WINDOWS",
    "FIX_CONFLICT_COMMAND_TEMPLATE",
    "FIX_CONFLICT_COMMAND_WINDOWS",
    "FIX_CI_COMMAND_TEMPLATE",
    "FIX_CI_COMMAND_WINDOWS",
    "WORKFLOW_TEMPLATES",
    "PRIORITY_ORDER",
    "WORKFLOW_MAPPING",
]
