"""CLI command handler for file size checking."""

import argparse
import logging
import sys
from pathlib import Path

from mcp_coder.checks.file_sizes import (
    check_file_sizes,
    count_lines,
    load_allowlist,
    render_allowlisted,
    render_output,
)
from mcp_coder.mcp_workspace import is_path_gitignored
from mcp_coder.utils.fs import check_path_within
from mcp_coder.utils.text_io import write_repo_text

from ..shared_args import add_project_dir_arg

logger = logging.getLogger(__name__)

DEFAULT_MAX_LINES = 600

_BOM = chr(0xFEFF)  # UTF-8 byte order mark, decoded

_DEFAULT_HEADER = (
    "# Large files allowlist - files allowed to exceed the line limit\n"
    "# update with: mcp-coder check file-size --update-allowlist --max-lines <N>\n"
    "\n"
)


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


def _split_header(text: str) -> str:
    """Return the leading comment and blank lines up to the first entry.

    The lines are kept verbatim (``text`` has LF line endings); a non-empty
    header always ends with a newline so entries start on their own line.
    """
    header_lines: list[str] = []
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            break
        header_lines.append(line)
    header = "".join(header_lines)
    if header and not header.endswith("\n"):
        header += "\n"
    return header


def _keep_unscanned(entry: str, project_dir: Path) -> bool:
    """Return True for an entry the scan cannot see that must stay allowlisted.

    The scan skips gitignored files and counts no lines for files that are
    not UTF-8, so such entries always look stale. They are kept only when
    spelled canonically (relative, forward slashes, on-disk casing, inside
    the project) and naming an existing file.
    """
    path = project_dir / entry
    try:
        relative = path.resolve().relative_to(project_dir.resolve()).as_posix()
    except (ValueError, OSError):
        return False
    return (
        relative == entry
        and path.is_file()
        and (is_path_gitignored(entry, project_dir) or count_lines(path) == -1)
    )


def _update_allowlist(
    project_dir: Path, allowlist_path: Path, text: str | None, max_lines: int
) -> int:
    """Rewrite the allowlist as its header plus the sorted entries still needed.

    Entries are the current violations plus the old entries that are still
    over the limit or cannot be scanned. The file is written only when its
    text changes.

    Returns:
        0 when updated, up to date, or no allowlist is needed; 2 on a write
        error.
    """
    current = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    old = {e.removeprefix(_BOM) for e in load_allowlist(allowlist_path)} - {""}

    result = check_file_sizes(project_dir, max_lines, old)
    stale = set(result.stale_entries)
    new = (old - stale) | {e for e in stale if _keep_unscanned(e, project_dir)}
    for violation in result.violations:
        if "#" in violation.path:
            # The allowlist cuts every line at '#', so the entry could never match.
            print(
                f"Warning: cannot allowlist {violation.path}: "
                "'#' starts a comment in the allowlist",
                file=sys.stderr,
            )
        else:
            new.add(violation.path)

    if text is None and not new:
        print(f"No files exceed {max_lines} lines; no allowlist is needed.")
        return 0

    header = (
        _DEFAULT_HEADER if text is None else _split_header(current.removeprefix(_BOM))
    )
    computed = header + "".join(f"{entry}\n" for entry in sorted(new))
    if computed == current:
        print(f"{allowlist_path} is up to date.")
        return 0

    try:
        write_repo_text(allowlist_path, computed)
    except (OSError, UnicodeEncodeError) as exc:
        print(f"Cannot write allowlist {allowlist_path}: {exc}", file=sys.stderr)
        return 2

    added = sorted(new - old)
    removed = sorted(old - new)
    print(f"Updated {allowlist_path}:")
    for entry in added:
        print(f"  + {entry}")
    for entry in removed:
        print(f"  - {entry}")
    if not added and not removed:
        print("  reformatted (no entries added or removed)")
    return 0


def execute_check_file_sizes(args: argparse.Namespace) -> int:
    """Execute file size check command.

    Args:
        args: Parsed command line arguments

    Returns:
        Exit code: 0 for pass, show mode or a successful update, 1 for
        violations, 2 when the allowlist cannot be read or written, lies
        outside the project, or update mode lacks --max-lines
    """
    project_dir = Path(args.project_dir) if args.project_dir else Path.cwd()
    project_dir = project_dir.resolve()
    allowlist_path = project_dir / args.allowlist_file
    max_lines = DEFAULT_MAX_LINES if args.max_lines is None else args.max_lines

    logger.info(f"Checking file sizes in {project_dir}")
    logger.debug(f"Max lines: {max_lines}, Allowlist: {args.allowlist_file}")

    if args.update_allowlist:
        if args.max_lines is None:
            print(
                "--update-allowlist requires --max-lines (CI uses 750)",
                file=sys.stderr,
            )
            return 2
        try:
            check_path_within(args.allowlist_file, project_dir)
        except (ValueError, OSError) as exc:
            print(
                f"Invalid allowlist file {args.allowlist_file}: {exc}",
                file=sys.stderr,
            )
            return 2

    try:
        text = _read_allowlist_text(allowlist_path)
    except (OSError, UnicodeDecodeError) as exc:
        print(f"Cannot read allowlist {allowlist_path}: {exc}", file=sys.stderr)
        return 2

    if args.update_allowlist:
        return _update_allowlist(project_dir, allowlist_path, text, args.max_lines)

    allowlist = load_allowlist(allowlist_path)

    if args.show_allowlisted:
        print(render_allowlisted(project_dir, max_lines, allowlist))
        return 0

    result = check_file_sizes(project_dir, max_lines, allowlist)
    print(render_output(result, max_lines))
    return 0 if result.passed else 1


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
