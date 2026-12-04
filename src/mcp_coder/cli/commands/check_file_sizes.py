"""CLI command handler for file size checking."""

import argparse
import logging
import sys
from pathlib import Path

from mcp_coder.checks.file_sizes import (
    check_file_sizes,
    load_allowlist,
    render_allowlisted,
    render_output,
)

logger = logging.getLogger(__name__)

DEFAULT_MAX_LINES = 600


def _read_allowlist_text(path: Path) -> str | None:
    """Return the allowlist text, or None when the file does not exist.

    Upstream ``load_allowlist`` returns an empty set for a directory and
    swallows read errors, which would silently disable the allowlist. This
    raw read lets them propagate: ``OSError`` for a directory or a denied
    read, ``UnicodeDecodeError`` for a file that is not UTF-8.
    """
    try:
        return path.read_bytes().decode("utf-8")
    except FileNotFoundError:
        return None


def execute_check_file_sizes(args: argparse.Namespace) -> int:
    """Execute file size check command.

    Args:
        args: Parsed command line arguments

    Returns:
        Exit code: 0 for pass or show mode, 1 for violations,
        2 when the allowlist exists but cannot be read
    """
    project_dir = Path(args.project_dir) if args.project_dir else Path.cwd()
    project_dir = project_dir.resolve()
    allowlist_path = project_dir / args.allowlist_file
    max_lines = DEFAULT_MAX_LINES if args.max_lines is None else args.max_lines

    logger.info(f"Checking file sizes in {project_dir}")
    logger.debug(f"Max lines: {max_lines}, Allowlist: {args.allowlist_file}")

    try:
        _read_allowlist_text(allowlist_path)
    except (OSError, UnicodeDecodeError) as exc:
        print(f"Cannot read allowlist {allowlist_path}: {exc}", file=sys.stderr)
        return 2

    allowlist = load_allowlist(allowlist_path)

    if args.show_allowlisted:
        print(render_allowlisted(project_dir, max_lines, allowlist))
        return 0

    result = check_file_sizes(project_dir, max_lines, allowlist)
    print(render_output(result, max_lines))
    return 0 if result.passed else 1
