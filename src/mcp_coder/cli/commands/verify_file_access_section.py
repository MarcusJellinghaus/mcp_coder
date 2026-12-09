"""FILE ACCESS section of the verify command."""

from pathlib import Path

from ...mcp_workspace import format_file_access_section, verify_file_access
from ...utils.verify_render import Row, SectionBuilder
from .verify_sections import _lookup_reference_projects


def _print_file_access_section(
    project_dir: Path,
    mcp_config_path: str | None,
    env_vars: dict[str, str],
    symbols: dict[str, str],
    out: SectionBuilder,
) -> bool:
    """Print FILE ACCESS: workspace, accepted references, rejected references.

    Same rows as ``mcp-workspace verify``. A reference whose path does not
    exist is a warning only. Opens and closes the section on *out*.

    Args:
        project_dir: Workspace directory.
        mcp_config_path: Resolved ``.mcp.json`` path, or None.
        env_vars: Variables used to resolve ``${...}`` placeholders.
        symbols: Dict with 'success', 'failure', 'warning' keys.
        out: Builder the section is rendered through.

    Returns:
        False when any row is [ERR].
    """
    out.open("FILE ACCESS")
    workspace = verify_file_access(project_dir)
    ok = workspace["overall_ok"]
    out.add(*format_file_access_section(workspace, symbols, label="workspace"))
    try:
        accepted, rejected = _lookup_reference_projects(
            project_dir, mcp_config_path, env_vars
        )
    except Exception as exc:  # pylint: disable=broad-except
        # verify must not crash; the upstream message is credential-scrubbed
        out.add(Row("reference projects", symbols["failure"], str(exc), wrap=True))
        out.close()
        return False
    for name, path in accepted:
        if not path.exists():
            out.add(Row(name, symbols["warning"], "path not found"))
            continue
        result = verify_file_access(path)
        ok &= result["overall_ok"]
        out.add(*format_file_access_section(result, symbols, label=name))
    for label, reason in rejected:
        out.add(Row(label, symbols["failure"], f"rejected: {reason}"))
        ok = False
    out.close()
    return ok
