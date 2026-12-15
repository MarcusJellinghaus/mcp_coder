"""Rebase command implementation.

This module provides the CLI command interface for the LLM rebase, which
rebases the current feature branch onto its base branch, resolves conflicts +
verifies via a single LLM session, and force-pushes with
``--force-with-lease``.

The exit-code contract of ``mcp-coder rebase`` lives here (``exit_code``):
    0 = success or no-op, 1 = aborted (needs human),
    2 = error / push rejected / branch moved.
"""

import argparse
import logging

from ...utils.log_utils import OUTPUT
from ...workflow_steps.rebase import (
    RebaseOutcome,
    rebase_settings_file,
    run_llm_rebase,
)
from ...workflows.utils import resolve_project_dir
from ..shared_args import (
    add_llm_method_arg,
    add_mcp_config_arg,
    add_project_dir_arg,
    add_settings_arg,
)
from ..utils import (
    parse_llm_method_from_args,
    resolve_claude_cwd,
    resolve_claude_settings_path,
    resolve_llm_method,
    resolve_mcp_config_path,
)

logger = logging.getLogger(__name__)


def exit_code(outcome: RebaseOutcome) -> int:
    """Exit-code contract of ``mcp-coder rebase``: 0 ok, 1 needs human, 2 error.

    Args:
        outcome: The outcome of the LLM rebase.

    Returns:
        0 on success or no-op, 1 when a person must look, 2 otherwise
        (error, push rejected, branch moved).
    """
    if outcome.ok:
        return 0
    return 1 if outcome.needs_human else 2


def _resolve_rebase_settings(
    settings_arg: str | None, project_dir: str | None
) -> str | None:
    """Resolve an explicit ``--settings`` path for the rebase LLM session.

    When ``--settings`` is provided explicitly, delegate to the standard
    resolver; it replaces the generated settings entirely. Otherwise return
    None so ``rebase_settings_file`` materializes the least-privilege
    ``rebase_settings``, bypassing the broad ``settings.local.json``
    auto-detect.

    Args:
        settings_arg: Explicit ``--settings`` path, or None.
        project_dir: Project directory used as the base for relative paths.

    Returns:
        Absolute path to the explicit settings file, or None.
    """
    if settings_arg is None:
        return None
    resolved = resolve_claude_settings_path(settings_arg, project_dir=project_dir)
    # Explicit paths are strict: the resolver returns a str or raises.
    assert resolved is not None  # noqa: S101  # nosec B101
    return resolved


def execute_rebase(args: argparse.Namespace) -> int:
    """Execute the automated rebase workflow command.

    Args:
        args: Parsed command line arguments with:
            - project_dir: Optional project directory path
            - llm_method: LLM method to use ('claude' or 'langchain')
            - mcp_config: Optional MCP config path
            - settings: Optional Claude settings path
            - base_branch: Optional explicit base branch

    Returns:
        int: Exit code (0 success/no-op, 1 aborted, 2 error). Caught boundary
        errors (invalid args, unexpected exceptions) return 2 — no LLM ran, so
        they are errors, not a needs-human abort.
    """
    try:
        project_dir = resolve_project_dir(args.project_dir)
        project_dir = resolve_claude_cwd(project_dir)

        logger.debug("Project directory: %s", project_dir)

        llm_method, _ = resolve_llm_method(args.llm_method)
        provider = parse_llm_method_from_args(llm_method)

        mcp_config = resolve_mcp_config_path(
            args.mcp_config, project_dir=args.project_dir
        )
        explicit_settings = _resolve_rebase_settings(args.settings, args.project_dir)

        with rebase_settings_file(
            project_dir, "rebase", explicit_settings
        ) as settings_file:
            return exit_code(
                run_llm_rebase(
                    project_dir,
                    provider,
                    args.base_branch,
                    mcp_config,
                    settings_file,
                )
            )

    except ValueError as e:
        logger.error(f"Invalid project directory: {e}")
        return 2

    except KeyboardInterrupt:
        logger.log(OUTPUT, "Operation cancelled by user.")
        return 1

    except Exception as e:  # pylint: disable=broad-exception-caught  # top-level CLI error boundary
        logger.error(f"Unexpected error in rebase command: {e}", exc_info=True)
        return 2


def configure_rebase(parser: argparse.ArgumentParser) -> None:
    """Add the rebase command's arguments."""
    parser.epilog = (
        "Exit codes: 0 = success or no-op (already current), "
        "1 = aborted / needs human, "
        "2 = error (bad repo/args, push rejected, branch moved)."
    )
    add_project_dir_arg(parser)
    add_llm_method_arg(parser)
    add_mcp_config_arg(parser)
    add_settings_arg(parser)
    parser.add_argument(
        "--base-branch",
        type=str,
        default=None,
        metavar="BRANCH",
        help="Base branch to rebase onto (default: auto-detect; needed only when "
        "the detected base is not main/master and not named in the issue's "
        "### Base Branch; only honoured when the issue body is trusted — see "
        "docs/repository-setup/github.md)",
    )
