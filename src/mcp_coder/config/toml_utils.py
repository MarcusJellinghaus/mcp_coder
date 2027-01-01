"""Shared TOML helpers.

Formatting of TOML parse errors lives here so that both the user-level config
reader (``user_config``) and the project-level reader (``pyproject_config``)
can report syntax errors the same way.
"""

import logging
import re
import tomllib
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Curly quotes pasted from chat windows or documents (U+201C/U+201D/U+2018/U+2019)
_SMART_QUOTES = "“”‘’"

# The tomllib messages that quote a key or table name
_QUOTED_NAME = re.compile(
    r"^(Cannot declare|Cannot mutate immutable namespace|Cannot redefine namespace"
    r"|Duplicate inline table key) .*?"
    r"(?P<tail>(?: twice)? \((?:at line \d+, column \d+|at end of document)\))$"
)

# Project files that may hold [tool.mcp-coder.*] tables, in lookup order
MCP_CODER_CONFIG_FILES = ("pyproject.toml", "mcp-coder.toml")


class TomlReadError(ValueError):
    """A TOML file exists but cannot be read or parsed."""

    def __init__(self, path: Path, message: str) -> None:
        """Store the file that failed alongside the message.

        Args:
            path: The TOML file that could not be read or parsed.
            message: User-facing message; names the file.
        """
        super().__init__(message)
        self.path = path


def load_toml(path: Path, *, strict: bool = False) -> dict[str, Any]:
    """Load and parse a TOML file.

    Args:
        path: Path to the TOML file.
        strict: Raise on a malformed or unreadable file instead of
            returning an empty dict. A missing file is never an error.

    Returns:
        Parsed TOML data, or an empty dict when the file is absent (or
        malformed and strict is False).

    Raises:
        TomlReadError: If strict is True and the file exists but cannot be
            read or parsed. The message names the file.
    """
    if not path.exists():
        return {}

    try:
        with open(path, "rb") as f:
            data: dict[str, Any] = tomllib.load(f)
            return data
    except tomllib.TOMLDecodeError as e:
        if strict:
            raise TomlReadError(path, format_toml_error(path, e)) from e
        return {}
    except OSError as e:
        if strict:
            raise TomlReadError(path, f"Error reading {path}\n{e}") from e
        return {}


def mcp_coder_section(
    data: dict[str, Any], label: str, table: str | None = None
) -> dict[str, Any]:
    """Return [tool.mcp-coder] (or [tool.mcp-coder.<table>]) of parsed TOML data.

    Args:
        data: Parsed TOML data.
        label: Names the file in error messages.
        table: Optional table name below [tool.mcp-coder].

    Returns:
        The innermost table; an empty dict when a level is missing.

    Raises:
        ValueError: If 'tool', 'mcp-coder' or *table* is present but not a
            table. Plain ValueError, not TomlReadError: the file itself parsed.
    """
    keys = ("tool", "mcp-coder") + ((table,) if table else ())
    section = data
    for key in keys:
        value = section.get(key, {})
        if not isinstance(value, dict):
            raise ValueError(
                f"Invalid {key!r} in {label}: expected a table, "
                f"got {type(value).__name__}: {value!r}"
            )
        section = value
    return section


def find_mcp_coder_table(project_dir: Path, table: str) -> tuple[str, Any] | None:
    """Return (file name, raw value) of [tool.mcp-coder.<table>], or None.

    Each table is looked up on its own, so different tables may live in
    different files.

    Args:
        project_dir: Project root containing pyproject.toml / mcp-coder.toml.
        table: Name of the table below [tool.mcp-coder].

    Returns:
        The file name and the raw TOML value, or None when no file defines
        the table.

    Raises:
        ValueError: If a file is malformed, 'tool'/'mcp-coder' is not a
            table, or both files define the table.
    """
    found: dict[str, Any] = {}
    for file_name in MCP_CODER_CONFIG_FILES:
        data = mcp_coder_section(
            load_toml(project_dir / file_name, strict=True), file_name
        )
        value = data.get(table)
        if value is not None:
            found[file_name] = value

    if len(found) == 2:
        raise ValueError(
            f"Both {' and '.join(MCP_CODER_CONFIG_FILES)} in {project_dir} define "
            f"[tool.mcp-coder.{table}]; keep one"
        )
    if not found:
        return None
    return next(iter(found.items()))


def find_mcp_coder_table_lenient(project_dir: Path, key: str) -> tuple[str, Any] | None:
    """Like find_mcp_coder_table, but log a warning and return None on a problem.

    Run-time readers use this so a malformed file, a non-table
    'tool'/'mcp-coder', or the key in both files falls back to the default
    instead of crashing.

    Args:
        project_dir: Project root containing pyproject.toml / mcp-coder.toml.
        key: Name of the key or table below [tool.mcp-coder].

    Returns:
        The file name and the raw TOML value, or None when no file defines
        the key or the lookup failed (a warning is logged).
    """
    try:
        return find_mcp_coder_table(project_dir, key)
    except ValueError as exc:
        logger.warning("%s; using the default for [tool.mcp-coder] %s", exc, key)
        return None


def toml_error_line(error: tomllib.TOMLDecodeError) -> int | None:
    """Return the line number of a TOML parse error.

    The pattern is anchored at the end because a quoted key name in the
    message can itself contain "at line 9".

    Args:
        error: The TOMLDecodeError from tomllib

    Returns:
        The 1-based line, or None for an error at the end of the document.
    """
    match = re.search(r"\(at line (\d+), column \d+\)$", str(error))
    return int(match.group(1)) if match else None


def _without_names(message: str) -> str:
    """Cut the quoted key or table name out of a tomllib error message.

    Returns:
        The message without the name, which is file content.
    """
    reason = _QUOTED_NAME.sub(r"\1\g<tail>", message)
    return reason.replace("Cannot declare twice", "Cannot declare a table twice")


def format_toml_error(
    file_path: Path, error: tomllib.TOMLDecodeError, *, show_content: bool = True
) -> str:
    """Format TOML parse error in Python SyntaxError style.

    Args:
        file_path: Path to the config file that failed to parse
        error: The TOMLDecodeError from tomllib
        show_content: False for files holding secrets: the message then has no
            line content, no pointer and no key or table names.

    Returns:
        Formatted error string with file path, line content, and pointer
    """
    # TOMLDecodeError has lineno/colno attributes (added in Python 3.11)
    # but type stubs may not include them
    line_num: int | None = getattr(error, "lineno", None)
    col_num: int | None = getattr(error, "colno", None)

    # If attributes aren't available, try to extract from error message
    # Error message format: "... (at line X, column Y)"
    if line_num is None:
        match = re.search(r"at line (\d+)", str(error))
        if match:
            line_num = int(match.group(1))
    if col_num is None:
        match = re.search(r"column (\d+)", str(error))
        if match:
            col_num = int(match.group(1))

    if not show_content:
        line_num = toml_error_line(error)

    # Build the file/line header
    header = f'  File "{file_path}"'
    if show_content or line_num is not None:
        header += f", line {line_num}"
    lines = [header]

    # Offending line content - stays empty when the file can't be read
    error_line = ""

    # Try to read the error line from the file
    try:
        file_content = file_path.read_text(encoding="utf-8")
        file_lines = file_content.splitlines()

        # Check if line number is valid (1-based)
        if line_num is not None and 1 <= line_num <= len(file_lines):
            error_line = file_lines[line_num - 1].rstrip()
            if show_content:
                lines.append(f"    {error_line}")

                # Add pointer at column position (1-based to 0-based)
                if col_num is not None and col_num >= 1:
                    pointer_pos = col_num - 1
                    lines.append("    " + " " * pointer_pos + "^")
    except (OSError, UnicodeDecodeError):
        # File can't be read - skip line content
        pass

    # Add the error message
    error_str = str(error) if show_content else _without_names(str(error))
    lines.append(f"TOML parse error: {error_str}")

    # Add hint for common Windows path backslash issues
    if "Invalid" in error_str and ("hex" in error_str or "escape" in error_str):
        lines.append("")
        lines.append("Hint: Backslashes in paths need escaping in TOML.")
        lines.append('  Use forward slashes: "C:/Users/..."')
        lines.append("  Or single quotes:    'C:\\Users\\...'")

    # Add hint for curly/smart quotes pasted from a chat window or a document
    if any(ch in error_line for ch in _SMART_QUOTES):
        lines.append("")
        lines.append("Hint: Curly/smart quotes are not valid TOML string delimiters.")
        lines.append("  Use straight quotes: \"value\" or 'value'")

    return "\n".join(lines)
