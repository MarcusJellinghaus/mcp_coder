"""Argument definitions for MCP Coder CLI commands.

Each ``configure_<name>(parser)`` function adds one command's arguments to the
subparser that ``cli.main.build_parser`` created for it; the registry names the
function in the command's ``configure`` target.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ..utils.argparse_types import positive_int
from ..workflow_steps.constants import CI_MAX_FIX_ATTEMPTS
from .shared_args import (
    add_llm_method_arg,
    add_mcp_config_arg,
    add_project_dir_arg,
    add_settings_arg,
)


def configure_prompt(parser: argparse.ArgumentParser) -> None:
    """Add the prompt command's arguments."""
    parser.add_argument("prompt", help="The prompt to send to Claude")
    add_project_dir_arg(parser)
    parser.add_argument(
        "--store-response",
        action="store_true",
        help="Save session to .mcp-coder/responses/ for later continuation",
    )

    # Session continuation options (mutually exclusive with each other)
    continue_group = parser.add_mutually_exclusive_group()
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

    parser.add_argument(
        "--session-id",
        type=str,
        metavar="ID",
        help="Direct session ID for continuation (overrides file-based options)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=60,
        metavar="SECONDS",
        help="API request timeout in seconds (default: 60)",
    )
    add_llm_method_arg(parser)
    parser.add_argument(
        "--output-format",
        choices=["rendered", "text", "json", "session-id", "ndjson", "json-raw"],
        default="rendered",
        metavar="FORMAT",
        help="Output format: rendered (default, human-friendly streaming), text (plain streaming), ndjson (streaming NDJSON events), json-raw (streaming raw events), json (blocking, complete response), session-id (blocking, only session_id)",
    )
    add_mcp_config_arg(parser)
    add_settings_arg(parser)
    parser.add_argument(
        "--add-system-prompts",
        action="store_true",
        help="Inject system and project prompts into the LLM request",
    )


def configure_commit(parser: argparse.ArgumentParser) -> None:
    """Add the commit command's arguments."""
    parser.add_argument(
        "--preview",
        action="store_true",
        help="Show generated message and ask for confirmation before committing",
    )
    add_llm_method_arg(parser)
    add_project_dir_arg(parser)
    parser.add_argument(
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


def configure_check_branch_status(parser: argparse.ArgumentParser) -> None:
    """Add the check branch-status command's arguments."""
    add_project_dir_arg(parser)
    parser.add_argument(
        "--ci-timeout",
        type=_validate_ci_timeout,
        default=0,
        metavar="SECONDS",
        help="Wait up to N seconds for CI completion (default: 0 = no wait)",
    )
    parser.add_argument(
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
    parser.add_argument(
        "--llm-truncate",
        action="store_true",
        help="Truncate output for LLM consumption",
    )
    add_llm_method_arg(parser)
    add_mcp_config_arg(parser)
    add_settings_arg(parser)
    parser.add_argument(
        "--wait-for-pr",
        action="store_true",
        help="Wait for PR creation, then proceed with normal branch-status check",
    )
    parser.add_argument(
        "--pr-timeout",
        type=_validate_pr_timeout,
        default=600,
        metavar="SECONDS",
        help="Max seconds to wait for PR to appear (default: 600) (only used with --wait-for-pr)",
    )
    parser.add_argument(
        "--fail-on-reviews",
        action="store_true",
        help="Exit non-zero unless PR reviews are proven clean; also renders the "
        "Review Gate header (default: off = informational)",
    )


def configure_check_file_size(parser: argparse.ArgumentParser) -> None:
    """Add the check file-size command's arguments."""
    parser.add_argument(
        "--max-lines",
        type=int,
        default=None,
        help="Maximum lines per file; 600 when omitted, except that "
        "--update-allowlist requires an explicit value",
    )
    file_size_mode = parser.add_mutually_exclusive_group()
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
    parser.add_argument(
        "--allowlist-file",
        type=str,
        default=".large-files-allowlist",
        help="Path to allowlist file (default: .large-files-allowlist)",
    )
    add_project_dir_arg(parser)


def configure_config_get(parser: argparse.ArgumentParser) -> None:
    """Add the config get command's arguments."""
    parser.epilog = (
        "Exit codes:\n"
        "  0  values printed\n"
        "  1  wrong TOML type, or config.toml cannot be parsed\n"
        "  2  key not readable via config get, or usage error"
    )
    parser.add_argument(
        "key",
        nargs="?",
        default=None,
        metavar="SECTION[.KEY]",
        help="Readable key or section; omit for all readable keys",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print {key: {value, source[, warning]}} as JSON",
    )


def configure_issue_timeline(parser: argparse.ArgumentParser) -> None:
    """Add the issue-timeline command's arguments."""
    parser.epilog = (
        "Exit codes:\n"
        "  0  Timeline printed; the issue exists and at least one part loaded\n"
        "  1  Timeline printed, but the issue does not exist or every part failed\n"
        "  2  Error (unknown --repo, no git repo or origin remote in the current\n"
        "     directory, usage error)"
    )
    parser.add_argument("issue", type=positive_int, help="GitHub issue or PR number")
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


def configure_verify(parser: argparse.ArgumentParser) -> None:
    """Add the verify command's arguments."""
    parser.add_argument(
        "--check-models",
        action="store_true",
        help="List available models for the configured LangChain backend (requires network)",
    )
    add_project_dir_arg(parser)
    add_llm_method_arg(parser)
    add_mcp_config_arg(parser, help="Path to .mcp.json for MCP agent smoke test")
    add_settings_arg(parser)
    parser.add_argument(
        "--list-mcp-tools",
        action="store_true",
        help="List MCP tools with descriptions grouped by server",
    )


def configure_init(parser: argparse.ArgumentParser) -> None:
    """Add the init command's arguments."""
    parser.add_argument(
        "--just-skills",
        action="store_true",
        help="Deploy skills, agents and knowledge base only; skip config creation",
    )
    parser.add_argument(
        "--update",
        action="store_true",
        help=(
            "Overwrite deployed .claude/ files that differ from the bundled copy; "
            "never deletes; prints one line per file"
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="With --update: print the per-file plan and write nothing",
    )
    add_project_dir_arg(
        parser, help="Target project directory (default: current directory)"
    )


def configure_setup(parser: argparse.ArgumentParser) -> None:
    """Add the setup command's arguments."""
    add_project_dir_arg(
        parser, help="Project directory to set up (default: current directory)"
    )
    mode_group = parser.add_mutually_exclusive_group()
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
    parser.add_argument(
        "--skip-overrides",
        action="store_true",
        help="Skip the [tool.mcp-coder.install-from-github] step in the python "
        "built-in step.",
    )


def configure_install(parser: argparse.ArgumentParser) -> None:
    """Add the install command's arguments."""
    parser.add_argument(
        "target",
        type=Path,
        help="Directory that will hold <target>/.venv and copied configs.",
    )
    parser.add_argument(
        "--source",
        choices=("git", "pypi", "local"),
        default="git",
        help="Where to install mcp-coder from (default: git).",
    )
    parser.add_argument(
        "--ref",
        default="main",
        help="Git ref (branch/tag/sha) for --source=git. Default: main.",
    )
    parser.add_argument(
        "--local-path",
        type=Path,
        default=None,
        help="Path to a local checkout (required for --source=local). Also "
        "determines which pyproject.toml is read for the extras policy and "
        "the GitHub overrides. Default: <target>.",
    )
    parser.add_argument(
        "--extras",
        default=None,
        help='Extras to install, e.g. "dev" or "dev,mlflow". Pass "" for no '
        "extras (typical with --source=pypi). Default: the "
        "[tool.mcp-coder.install] extras from the pyproject.toml at "
        '--local-path, or "dev".',
    )
    parser.add_argument(
        "--extra-packages",
        default="",
        help="Space-separated extra packages installed after the main "
        'install (e.g. "langchain mlflow").',
    )
    parser.add_argument(
        "--use-sync",
        action="store_true",
        help="For --source=local: use the uv.lock-honoring install sequence "
        "(uv venv + uv sync --extra <extras> + GitHub overrides + uv pip "
        "install -e . --no-deps) instead of a single uv pip install. "
        "Reproducible builds via the project's uv.lock.",
    )
    parser.add_argument(
        "--skip-overrides",
        action="store_true",
        help="Skip the [tool.mcp-coder.install-from-github] step entirely. "
        "Use when whatever versions PyPI / the lock file provide are "
        "preferred over GitHub HEAD.",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Pass --refresh to uv so cached git clones are bypassed.",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Delete an existing .venv before creating a fresh one.",
    )
    parser.add_argument(
        "--python",
        default=sys.executable,
        help="Base interpreter for `python -m venv`. Default: current.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Dry-run mode: print every command without executing anything.",
    )
