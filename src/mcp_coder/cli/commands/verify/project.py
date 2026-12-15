"""PROJECT section of the verify command."""

from collections.abc import Callable
from pathlib import Path

from ....config.toml_utils import MCP_CODER_CONFIG_FILES
from ....install.setup_state import SetupProblem, SetupState
from ....llm.claude_settings import EnvOverride
from ....utils.pyproject_config import get_format_code, has_legacy_format_code_key
from ....utils.setup_config import SetupConfig
from ....utils.toolkit import VerifyItem
from ....utils.verify_render import Row, SectionBuilder
from .project_keys import key_warning_rows
from .project_setup import claude_settings_rows, setup_rows
from .project_toolkit import check_type_hints_row, toolkit_rows


def _format_code_row(
    project_dir: Path, symbols: dict[str, str], out: SectionBuilder, indent: int = 4
) -> bool:
    """Add the ``[tool.mcp-coder] format_code`` row to *out*, naming its source.

    Args:
        project_dir: Path to the project directory.
        symbols: Dict with 'success', 'failure', 'warning' keys.
        out: Builder the row is added to.
        indent: Indent of the row.

    Returns:
        False if the value is invalid (row added as [ERR]).
    """
    try:
        setting = get_format_code(project_dir)
    except ValueError as exc:
        out.add(Row("format_code", symbols["failure"], str(exc), indent))
        return False
    if setting.source is None:
        value = "enabled (default)"
    else:
        state = "enabled" if setting.enabled else "disabled"
        value = f"{state} ({setting.source})"
    out.add(Row("format_code", symbols["success"], value, indent))
    return True


def _print_project_section(
    project_dir: Path,
    symbols: dict[str, str],
    out: SectionBuilder,
    claude_env: tuple[list[EnvOverride], list[str]] = ([], []),
    *,
    verify_toolkit: Callable[..., list[VerifyItem]],
    diagnose_setup: Callable[
        [Path, SetupConfig], tuple[list[SetupProblem], SetupState | None]
    ],
) -> None:
    """Print the PROJECT section: the project config files and tool config.

    One flat layout for every repo. Opens and closes the section on *out*.
    The ``Project config`` row never fails: without a config file the
    ``Toolkit`` row already reports [ERR].

    Args:
        project_dir: Path to the project directory.
        symbols: Dict with 'success', 'failure', 'warning' keys.
        out: Builder the section is rendered through.
        claude_env: ``(errors, warnings)`` from ``scan_claude_settings_env``.
        verify_toolkit: Passed to ``toolkit_rows``.
        diagnose_setup: Passed to ``setup_rows`` as ``diagnose``.
    """
    out.open("PROJECT")
    found = [n for n in MCP_CODER_CONFIG_FILES if (project_dir / n).is_file()]
    if found:
        out.add(Row("Project config", symbols["success"], ", ".join(found)))
    else:
        out.add(Row("Project config", symbols["warning"], "none"))
    _format_code_row(project_dir, symbols, out, indent=2)
    toolkit_rows(project_dir, symbols, out, indent=2, verify_toolkit=verify_toolkit)
    setup_rows(project_dir, symbols, out, indent=2, diagnose=diagnose_setup)
    claude_settings_rows(*claude_env, symbols, out, indent=2)
    if has_legacy_format_code_key(project_dir):
        out.add(
            Row(
                "legacy format_code",
                symbols["failure"],
                "[tool.mcp-coder.implement] format_code ignored"
                " — use [tool.mcp-coder] format_code",
            )
        )
    check_type_hints_row(project_dir, symbols, out)
    out.add(*key_warning_rows(project_dir, "PROJECT", symbols))
    out.close()
