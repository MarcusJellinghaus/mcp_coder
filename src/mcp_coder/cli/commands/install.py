"""Install command for the MCP Coder CLI."""

import argparse
import logging
import sys
from pathlib import Path

from ...install import InstallConfig, install

logger = logging.getLogger(__name__)


def execute_install(args: argparse.Namespace) -> int:
    """Install mcp-coder into a target environment.

    Args:
        args: Parsed command-line arguments.

    Returns:
        0 on success, 1 when the requested configuration or the
        pyproject.toml at --local-path is invalid. A failing install
        command exits the process directly.
    """
    try:
        config = InstallConfig.from_args(args)
        install(config)
    except ValueError as exc:
        logger.error(str(exc))
        return 1

    return 0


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
        '--local-path, or "dev". With --source=local --use-sync, "dev" is '
        "still requested when the project defines it (statically or as a "
        "dynamic optional-dependencies extra), is a uv workspace root, or is "
        "packaged without a [project] table; plain uv sync only when the "
        "project is known not to define dev.",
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
        "(uv venv + uv sync [--extra <extras>] + GitHub overrides + editable "
        "uv pip install -e . --no-deps, skipped when the project is not a "
        "package) instead of a single uv pip install. "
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
