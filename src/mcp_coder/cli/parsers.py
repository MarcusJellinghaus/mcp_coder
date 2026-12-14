"""Argument parser definitions for MCP Coder CLI commands.

This module contains functions that add subparser configurations for
each CLI command. Separating these from main.py helps manage file size
and improves maintainability.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, NoReturn

from ..workflow_steps.constants import CI_MAX_FIX_ATTEMPTS
from .command_catalog import COMMAND_DESCRIPTIONS
from .shared_args import (
    add_llm_method_arg,
    add_mcp_config_arg,
    add_project_dir_arg,
    add_settings_arg,
)


class HelpHintArgumentParser(argparse.ArgumentParser):
    """ArgumentParser subclass that appends a help hint on errors.

    On parse errors, prints a GNU-style hint:
        Try '<prog> --help' for more information.

    Subparsers automatically inherit this class via argparse internals.
    """

    def error(self, message: str) -> NoReturn:
        """Print usage, error message, and help hint, then exit with code 2."""
        self.print_usage(sys.stderr)
        self._print_message(f"{self.prog}: error: {message}\n", sys.stderr)
        self._print_message(
            f"Try '{self.prog} --help' for more information.\n", sys.stderr
        )
        self.exit(2)


class WideHelpFormatter(argparse.RawDescriptionHelpFormatter):
    """Custom formatter with wider help position for longer command names."""

    def __init__(
        self,
        prog: str,
        indent_increment: int = 2,
        max_help_position: int = 32,
        width: int | None = None,
    ) -> None:
        super().__init__(prog, indent_increment, max_help_position, width)


def add_prompt_parser(subparsers: Any) -> None:
    """Add the prompt command parser."""
    prompt_parser = subparsers.add_parser(
        "prompt",
        help=COMMAND_DESCRIPTIONS["prompt"],
        formatter_class=WideHelpFormatter,
    )
    prompt_parser.add_argument("prompt", help="The prompt to send to Claude")
    add_project_dir_arg(prompt_parser)
    prompt_parser.add_argument(
        "--store-response",
        action="store_true",
        help="Save session to .mcp-coder/responses/ for later continuation",
    )

    # Session continuation options (mutually exclusive with each other)
    continue_group = prompt_parser.add_mutually_exclusive_group()
    continue_group.add_argument(
        "--continue-session-from",
        type=str,
        metavar="FILE",
        help="Resume conversation from specific stored session file",
    )
    continue_group.add_argument(
        "--continue-session",
        action="store_true",
        help="Resume from most recent session (auto-discovers latest file)",
    )

    prompt_parser.add_argument(
        "--session-id",
        type=str,
        metavar="ID",
        help="Direct session ID for continuation (overrides file-based options)",
    )
    prompt_parser.add_argument(
        "--timeout",
        type=int,
        default=60,
        metavar="SECONDS",
        help="API request timeout in seconds (default: 60)",
    )
    add_llm_method_arg(prompt_parser)
    prompt_parser.add_argument(
        "--output-format",
        choices=["rendered", "text", "json", "session-id", "ndjson", "json-raw"],
        default="rendered",
        metavar="FORMAT",
        help="Output format: rendered (default, human-friendly streaming), text (plain streaming), ndjson (streaming NDJSON events), json-raw (streaming raw events), json (blocking, complete response), session-id (blocking, only session_id)",
    )
    add_mcp_config_arg(prompt_parser)
    add_settings_arg(prompt_parser)
    prompt_parser.add_argument(
        "--add-system-prompts",
        action="store_true",
        help="Inject system and project prompts into the LLM request",
    )


def add_commit_parsers(subparsers: Any) -> None:
    """Add the commit command parser."""
    commit_parser = subparsers.add_parser(
        "commit",
        help=COMMAND_DESCRIPTIONS["commit"],
        formatter_class=WideHelpFormatter,
    )
    commit_parser.add_argument(
        "--preview",
        action="store_true",
        help="Show generated message and ask for confirmation before committing",
    )
    add_llm_method_arg(commit_parser)
    add_project_dir_arg(commit_parser)
    commit_parser.add_argument(
        "--push",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Push to origin after commit; --no-push to skip",
    )


def _validate_ci_timeout(value: str) -> int:
    """Validate ci-timeout argument is non-negative integer.

    Returns:
        Validated non-negative integer value.

    Raises:
        ArgumentTypeError: If value is not a non-negative integer.
    """
    try:
        ivalue = int(value)
        if ivalue < 0:
            raise argparse.ArgumentTypeError("--ci-timeout must be non-negative")
        return ivalue
    except ValueError as exc:
        raise argparse.ArgumentTypeError("--ci-timeout must be an integer") from exc


def _validate_fix(value: str) -> int:
    """Validate fix argument is non-negative integer.

    Returns:
        Validated non-negative integer value.

    Raises:
        ArgumentTypeError: If value is not a non-negative integer.
    """
    try:
        ivalue = int(value)
        if ivalue < 0:
            raise argparse.ArgumentTypeError("--fix must be non-negative")
        return ivalue
    except ValueError as exc:
        raise argparse.ArgumentTypeError("--fix must be an integer") from exc


def _validate_pr_timeout(value: str) -> int:
    """Validate pr-timeout argument is non-negative integer.

    Returns:
        Validated non-negative integer value.

    Raises:
        ArgumentTypeError: If value is not a non-negative integer.
    """
    try:
        ivalue = int(value)
        if ivalue < 0:
            raise argparse.ArgumentTypeError("--pr-timeout must be non-negative")
        return ivalue
    except ValueError as exc:
        raise argparse.ArgumentTypeError("--pr-timeout must be an integer") from exc


def add_check_parsers(subparsers: Any) -> None:
    """Add check command parsers (branch-status, file-size)."""
    check_parser = subparsers.add_parser(
        "check", help="Check commands for branch and code status verification"
    )
    check_subparsers = check_parser.add_subparsers(
        dest="check_subcommand",
        help="Available check commands",
        metavar="SUBCOMMAND",
    )

    # check branch-status command
    branch_status_parser = check_subparsers.add_parser(
        "branch-status",
        help=COMMAND_DESCRIPTIONS["check branch-status"],
        formatter_class=WideHelpFormatter,
    )
    add_project_dir_arg(branch_status_parser)
    branch_status_parser.add_argument(
        "--ci-timeout",
        type=_validate_ci_timeout,
        default=0,
        metavar="SECONDS",
        help="Wait up to N seconds for CI completion (default: 0 = no wait)",
    )
    branch_status_parser.add_argument(
        "--fix",
        nargs="?",
        type=_validate_fix,
        const=CI_MAX_FIX_ATTEMPTS,
        default=0,
        metavar="N",
        help=(
            "Fix CI failures: up to N fix attempts "
            f"(no N: {CI_MAX_FIX_ATTEMPTS}; 0 = no fix)"
        ),
    )
    branch_status_parser.add_argument(
        "--llm-truncate",
        action="store_true",
        help="Truncate output for LLM consumption",
    )
    add_llm_method_arg(branch_status_parser)
    add_mcp_config_arg(branch_status_parser)
    add_settings_arg(branch_status_parser)
    branch_status_parser.add_argument(
        "--wait-for-pr",
        action="store_true",
        help="Wait for PR creation, then proceed with normal branch-status check",
    )
    branch_status_parser.add_argument(
        "--pr-timeout",
        type=_validate_pr_timeout,
        default=600,
        metavar="SECONDS",
        help="Max seconds to wait for PR to appear (default: 600) (only used with --wait-for-pr)",
    )
    branch_status_parser.add_argument(
        "--fail-on-reviews",
        action="store_true",
        help="Exit non-zero unless PR reviews are proven clean; also renders the "
        "Review Gate header (default: off = informational)",
    )

    # check file-size command
    file_size_parser = check_subparsers.add_parser(
        "file-size",
        help=COMMAND_DESCRIPTIONS["check file-size"],
        formatter_class=WideHelpFormatter,
    )
    file_size_parser.add_argument(
        "--max-lines",
        type=int,
        default=None,
        help="Maximum lines per file; 600 when omitted, except that "
        "--update-allowlist requires an explicit value",
    )
    file_size_mode = file_size_parser.add_mutually_exclusive_group()
    file_size_mode.add_argument(
        "--show-allowlisted",
        action="store_true",
        help="List every allowlist entry with its line count; marks removable entries",
    )
    file_size_mode.add_argument(
        "--update-allowlist",
        action="store_true",
        help="Rewrite the allowlist in place: add violations, drop removable "
        "entries, keep the header (requires --max-lines)",
    )
    file_size_parser.add_argument(
        "--allowlist-file",
        type=str,
        default=".large-files-allowlist",
        help="Path to allowlist file (default: .large-files-allowlist)",
    )
    add_project_dir_arg(file_size_parser)


def add_config_parsers(subparsers: Any) -> None:
    """Add the config command parsers (get)."""
    config_parser = subparsers.add_parser("config", help="Read user config values")
    config_subparsers = config_parser.add_subparsers(
        dest="config_subcommand",
        help="Available config commands",
        metavar="SUBCOMMAND",
    )

    get_parser = config_subparsers.add_parser(
        "get",
        help=COMMAND_DESCRIPTIONS["config get"],
        formatter_class=WideHelpFormatter,
        epilog=(
            "Exit codes:\n"
            "  0  values printed\n"
            "  1  wrong TOML type, or config.toml cannot be parsed\n"
            "  2  key not readable via config get, or usage error"
        ),
    )
    get_parser.add_argument(
        "key",
        nargs="?",
        default=None,
        metavar="SECTION[.KEY]",
        help="Readable key or section; omit for all readable keys",
    )
    get_parser.add_argument(
        "--json",
        action="store_true",
        help="Print {key: {value, source[, warning]}} as JSON",
    )


def _positive_int(value: str) -> int:
    """Validate a positional issue number is a positive integer.

    Returns:
        Validated positive integer value.

    Raises:
        ArgumentTypeError: If value is not an integer of at least 1.
    """
    try:
        ivalue = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"issue must be an integer, got '{value}'"
        ) from exc
    if ivalue < 1:
        raise argparse.ArgumentTypeError(f"issue must be positive, got {ivalue}")
    return ivalue


def add_issue_timeline_parser(subparsers: Any) -> None:
    """Add the issue-timeline command parser."""
    parser = subparsers.add_parser(
        "issue-timeline",
        help=COMMAND_DESCRIPTIONS["issue-timeline"],
        formatter_class=WideHelpFormatter,
        epilog=(
            "Exit codes:\n"
            "  0  Timeline printed; the issue exists and at least one part loaded\n"
            "  1  Timeline printed, but the issue does not exist or every part failed\n"
            "  2  Error (unknown --repo, no git repo or origin remote in the current\n"
            "     directory, usage error)"
        ),
    )
    parser.add_argument("issue", type=_positive_int, help="GitHub issue or PR number")
    parser.add_argument(
        "--repo",
        metavar="REPO",
        default=None,
        help="Coordinator section name or owner/repo "
        "(default: the current directory's origin remote)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the timeline model as JSON",
    )


def add_verify_parser(subparsers: Any) -> None:
    """Add the verify command parser."""
    verify_parser = subparsers.add_parser(
        "verify",
        help=COMMAND_DESCRIPTIONS["verify"],
        formatter_class=WideHelpFormatter,
    )
    verify_parser.add_argument(
        "--check-models",
        action="store_true",
        help="List available models for the configured LangChain backend (requires network)",
    )
    add_project_dir_arg(verify_parser)
    add_llm_method_arg(verify_parser)
    add_mcp_config_arg(verify_parser, help="Path to .mcp.json for MCP agent smoke test")
    add_settings_arg(verify_parser)
    verify_parser.add_argument(
        "--list-mcp-tools",
        action="store_true",
        help="List MCP tools with descriptions grouped by server",
    )


def add_init_parser(subparsers: Any) -> None:
    """Add the init command parser."""
    init_parser = subparsers.add_parser(
        "init",
        help=COMMAND_DESCRIPTIONS["init"],
        formatter_class=WideHelpFormatter,
    )
    init_parser.add_argument(
        "--just-skills",
        action="store_true",
        help="Deploy skills only, skip config creation",
    )
    add_project_dir_arg(
        init_parser, help="Target project directory (default: current directory)"
    )


def add_setup_parser(subparsers: Any) -> None:
    """Add the setup command parser."""
    setup_parser = subparsers.add_parser(
        "setup",
        help=COMMAND_DESCRIPTIONS["setup"],
        formatter_class=WideHelpFormatter,
    )
    add_project_dir_arg(
        setup_parser, help="Project directory to set up (default: current directory)"
    )
    mode_group = setup_parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--refresh",
        action="store_true",
        help="Pass --refresh to uv in the python built-in step.",
    )
    mode_group.add_argument(
        "--check",
        action="store_true",
        help="Report whether setup is current; run no step. Exit 0 OK, "
        "10 warnings (outdated, no setup record, errors), 11 a Claude settings "
        "file overrides a launcher variable.",
    )
    setup_parser.add_argument(
        "--skip-overrides",
        action="store_true",
        help="Skip the [tool.mcp-coder.install-from-github] step in the python "
        "built-in step.",
    )


def add_install_parser(subparsers: Any) -> None:
    """Add the install command parser."""
    install_parser = subparsers.add_parser(
        "install",
        help=COMMAND_DESCRIPTIONS["install"],
        formatter_class=WideHelpFormatter,
    )
    install_parser.add_argument(
        "target",
        type=Path,
        help="Directory that will hold <target>/.venv and copied configs.",
    )
    install_parser.add_argument(
        "--source",
        choices=("git", "pypi", "local"),
        default="git",
        help="Where to install mcp-coder from (default: git).",
    )
    install_parser.add_argument(
        "--ref",
        default="main",
        help="Git ref (branch/tag/sha) for --source=git. Default: main.",
    )
    install_parser.add_argument(
        "--local-path",
        type=Path,
        default=None,
        help="Path to a local checkout (required for --source=local). Also "
        "determines which pyproject.toml is read for the extras policy and "
        "the GitHub overrides. Default: <target>.",
    )
    install_parser.add_argument(
        "--extras",
        default=None,
        help='Extras to install, e.g. "dev" or "dev,mlflow". Pass "" for no '
        "extras (typical with --source=pypi). Default: the "
        "[tool.mcp-coder.install] extras from the pyproject.toml at "
        '--local-path, or "dev".',
    )
    install_parser.add_argument(
        "--extra-packages",
        default="",
        help="Space-separated extra packages installed after the main "
        'install (e.g. "langchain mlflow").',
    )
    install_parser.add_argument(
        "--use-sync",
        action="store_true",
        help="For --source=local: use the uv.lock-honoring install sequence "
        "(uv venv + uv sync --extra <extras> + GitHub overrides + uv pip "
        "install -e . --no-deps) instead of a single uv pip install. "
        "Reproducible builds via the project's uv.lock.",
    )
    install_parser.add_argument(
        "--skip-overrides",
        action="store_true",
        help="Skip the [tool.mcp-coder.install-from-github] step entirely. "
        "Use when whatever versions PyPI / the lock file provide are "
        "preferred over GitHub HEAD.",
    )
    install_parser.add_argument(
        "--refresh",
        action="store_true",
        help="Pass --refresh to uv so cached git clones are bypassed.",
    )
    install_parser.add_argument(
        "--clean",
        action="store_true",
        help="Delete an existing .venv before creating a fresh one.",
    )
    install_parser.add_argument(
        "--python",
        default=sys.executable,
        help="Base interpreter for `python -m venv`. Default: current.",
    )
    install_parser.add_argument(
        "--check",
        action="store_true",
        help="Dry-run mode: print every command without executing anything.",
    )
