"""Fix-conflict command implementation.

This module provides the CLI command interface for the fix-conflict
workflow, which rebases a PR with a detected merge conflict - git-only
first, then the LLM rebase on conflict - (dispatched from
``status-71:merge-conflict`` via Jenkins).
"""

import argparse
from typing import TYPE_CHECKING

from ...workflows.fix_conflict.core import run_fix_conflict_workflow
from ..shared_args import (
    add_auto_merge_arg,
    add_llm_method_arg,
    add_mcp_config_arg,
    add_project_dir_arg,
    add_settings_arg,
)

if TYPE_CHECKING:
    from ..context import CommandContext


def execute_fix_conflict(args: argparse.Namespace, ctx: "CommandContext") -> int:
    """Execute the fix-conflict workflow command.

    The pipeline resolves ``ctx`` with ``resolve_fix_conflict_context`` and
    wraps this call in the workflow error boundary. Without ``--settings``,
    ``ctx.settings_file`` is None and the LLM rebase uses the least-privilege
    rebase settings.

    Args:
        args: Parsed command line arguments.
        ctx: Resolved fix-conflict context.

    Returns:
        int: exit code from run_fix_conflict_workflow (0/1).
    """
    del args  # everything the workflow needs is in ctx
    return run_fix_conflict_workflow(
        ctx.project_dir,
        ctx.provider,
        ctx.mcp_config,
        ctx.settings_file,
        auto_merge=ctx.auto_merge,
    )


def configure_fix_conflict(parser: argparse.ArgumentParser) -> None:
    """Add the fix-conflict command's arguments."""
    add_project_dir_arg(parser)
    add_llm_method_arg(parser)
    add_mcp_config_arg(parser)
    add_settings_arg(parser)
    add_auto_merge_arg(parser)
