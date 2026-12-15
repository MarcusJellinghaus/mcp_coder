"""Shared run context of the workflow commands, resolved once by the pipeline.

The pipeline imports this module only inside its workflow path, so ``--help``
and light commands never load ``workflows.utils`` or ``cli.utils`` through it.
"""

import argparse
import logging
from dataclasses import dataclass
from pathlib import Path

from ..utils.crash_logging import enable_crash_logging
from ..workflows.utils import resolve_project_dir
from .utils import (
    log_command_startup,
    parse_llm_method_from_args,
    resolve_auto_merge,
    resolve_claude_cwd,
    resolve_claude_settings_path,
    resolve_issue_interaction_flags,
    resolve_llm_method,
    resolve_mcp_config_path,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CommandContext:
    """Values a workflow command needs besides its own arguments.

    Attributes:
        project_dir: Working directory of the Claude subprocess.
        provider: LLM provider parsed from ``--llm-method`` or the config.
        mcp_config: Absolute path of the MCP config file, if any.
        settings_file: Absolute path of the Claude settings file, if any.
        update_issue_labels: Whether the workflow updates issue labels.
        post_issue_comments: Whether the workflow posts issue comments.
        auto_merge: Whether the workflow merges its PR when nothing blocks it.
    """

    project_dir: Path
    provider: str
    mcp_config: str | None = None
    settings_file: str | None = None
    update_issue_labels: bool = False
    post_issue_comments: bool = False
    auto_merge: bool = False


def resolve_workflow_context(
    name: str, args: argparse.Namespace, *, auto_merge: bool = False
) -> CommandContext:
    """Resolve the context of a workflow command, logging its startup.

    The MCP config and settings paths are resolved against the raw
    ``args.project_dir`` (None means the current directory); everything else
    uses the resolved project directory. An invalid project directory raises
    ``ValueError`` from ``resolve_project_dir``.

    Args:
        name: Hyphenated command name, e.g. ``"create-plan"``.
        args: Parsed arguments with ``project_dir``, ``llm_method``,
            ``mcp_config``, ``settings`` and the issue interaction flags.
        auto_merge: Whether the command resolves ``--auto-merge`` (after the
            issue interaction flags); otherwise ``ctx.auto_merge`` is False.

    Returns:
        The resolved context.
    """
    project_dir = resolve_project_dir(args.project_dir)
    log_command_startup(name, project_dir)
    enable_crash_logging(project_dir, name)

    # Resolve the working directory for the Claude subprocess
    project_dir = resolve_claude_cwd(project_dir)

    logger.debug(f"Project directory: {project_dir}")

    llm_method, _ = resolve_llm_method(args.llm_method)
    provider = parse_llm_method_from_args(llm_method)

    mcp_config = resolve_mcp_config_path(args.mcp_config, project_dir=args.project_dir)
    settings_file = resolve_claude_settings_path(
        args.settings, project_dir=args.project_dir
    )

    # Resolve issue interaction flags (CLI > config > default)
    update_issue_labels, post_issue_comments = resolve_issue_interaction_flags(
        args, project_dir
    )
    merge = resolve_auto_merge(args, project_dir) if auto_merge else False

    return CommandContext(
        project_dir,
        provider,
        mcp_config,
        settings_file,
        update_issue_labels,
        post_issue_comments,
        merge,
    )


def resolve_fix_conflict_context(args: argparse.Namespace) -> CommandContext:
    """Resolve the context of the fix-conflict command, logging its startup.

    Unlike ``resolve_workflow_context``: ``--auto-merge`` is resolved right
    after crash logging, the project directory is not mapped to a Claude
    working directory, no issue interaction flags are resolved, and settings
    are resolved only when ``--settings`` is given, so the LLM rebase
    otherwise uses its least-privilege settings (no ``settings.local.json``
    auto-detection). An invalid project directory raises ``ValueError``.

    Args:
        args: Parsed arguments with ``project_dir``, ``llm_method``,
            ``mcp_config``, ``settings`` and ``auto_merge``.

    Returns:
        The resolved context.
    """
    project_dir = resolve_project_dir(args.project_dir)
    log_command_startup("fix-conflict", project_dir)
    enable_crash_logging(project_dir, "fix-conflict")
    auto_merge = resolve_auto_merge(args, project_dir)

    llm_method, _ = resolve_llm_method(args.llm_method)
    provider = parse_llm_method_from_args(llm_method)
    mcp_config = resolve_mcp_config_path(args.mcp_config, project_dir=args.project_dir)
    settings_file = (
        resolve_claude_settings_path(args.settings, project_dir=args.project_dir)
        if args.settings
        else None
    )

    return CommandContext(
        project_dir, provider, mcp_config, settings_file, auto_merge=auto_merge
    )
