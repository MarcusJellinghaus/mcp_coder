"""FILE ACCESS section of the verify command."""

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from ....mcp_workspace import (
    FileAccessVerification,
    _check_reference_projects,
    format_file_access_section,
)
from ....mcp_workspace_github import RepoIdentifier
from ....utils.env_placeholders import resolve_placeholders
from ....utils.toolkit_runner import WORKSPACE_SERVER
from ....utils.verify_render import Row, SectionBuilder
from .mcp import _load_mcp_json

AcceptedReference = tuple[str, Path, str | None]
"""An accepted reference project: ``(final name, path, owner/repo or None)``."""


def _reference_project_args(server_args: list[Any]) -> list[str]:
    """Return the ``--reference-project`` values in argument order.

    Accepts both ``--reference-project X`` and ``--reference-project=X``;
    non-string items and a trailing flag without a value are dropped.
    """
    prefix = "--reference-project="
    values: list[str] = []
    it = iter(server_args)
    for arg in it:
        if arg == "--reference-project":
            value = next(it, None)
            if isinstance(value, str):
                values.append(value)
        elif isinstance(arg, str) and arg.startswith(prefix):
            values.append(arg[len(prefix) :])
    return values


def _full_name(url: str | None) -> str | None:
    """Return ``owner/repo`` of *url*; None without a URL or when it can't be parsed.

    Only the ``owner/repo`` part leaves this function, never the URL itself,
    which can carry credentials.
    """
    if not url:
        return None
    try:
        return RepoIdentifier.from_repo_url(url).full_name
    except ValueError:
        return None


def _lookup_reference_projects(
    project_dir: Path, mcp_json_path: str | None, env_vars: Mapping[str, str] | None
) -> tuple[list[AcceptedReference], list[tuple[str, str]]]:
    """Validate the mcp-workspace server's ``--reference-project`` args.

    The server's own ``--project-dir`` arg is ignored; *project_dir* is used
    for the overlap checks. A missing or malformed ``.mcp.json``, or one
    without an ``mcp-workspace`` server, yields no references. Raises
    whatever ``_check_reference_projects`` raises, e.g. ``ValueError`` on an
    explicit URL that does not match the detected git remote.

    Args:
        project_dir: Workspace directory.
        mcp_json_path: Resolved ``.mcp.json`` path, or None.
        env_vars: Extra variables used to resolve ``${...}`` placeholders.

    Returns:
        Accepted ``(final name, path, owner/repo or None)`` in argument order
        and rejected ``(label, reason)`` pairs. ``owner/repo`` is None without
        a URL or when the URL can't be parsed. Never returns the raw URL or
        ``ReferenceProject``: the URL can keep credentials.
    """
    if mcp_json_path is None:
        return [], []
    try:
        data = _load_mcp_json(mcp_json_path)
    except (OSError, ValueError):
        return [], []
    servers = data.get("mcpServers") if isinstance(data, dict) else None
    server = servers.get(WORKSPACE_SERVER) if isinstance(servers, dict) else None
    server_args = server.get("args") if isinstance(server, dict) else None
    if not isinstance(server_args, list):
        return [], []
    raw = _reference_project_args(server_args)
    accepted, rejected = _check_reference_projects(
        [resolve_placeholders(r, env_vars)[0] for r in raw], project_dir
    )
    return [
        (name, ref.path, _full_name(ref.url)) for name, ref in accepted.items()
    ], rejected


def _print_file_access_section(
    project_dir: Path,
    mcp_config_path: str | None,
    env_vars: dict[str, str],
    symbols: dict[str, str],
    out: SectionBuilder,
    *,
    verify_file_access: Callable[[Path], FileAccessVerification],
    lookup: Callable[..., tuple[list[AcceptedReference], list[tuple[str, str]]]],
) -> list[AcceptedReference]:
    """Print FILE ACCESS: workspace, accepted references, rejected references.

    Same rows as ``mcp-workspace verify``. A reference whose path does not
    exist is a warning only. Opens and closes the section on *out*.
    Returns the accepted references so later sections reuse this lookup.

    Args:
        project_dir: Workspace directory.
        mcp_config_path: Resolved ``.mcp.json`` path, or None.
        env_vars: Variables used to resolve ``${...}`` placeholders.
        symbols: Dict with 'success', 'failure', 'warning' keys.
        out: Builder the section is rendered through.
        verify_file_access: Checks one directory's access rules.
        lookup: Returns the accepted and rejected reference projects.

    Returns:
        The accepted ``(name, path, owner/repo or None)`` references, or an
        empty list when the lookup raised.
    """
    out.open("FILE ACCESS")
    workspace = verify_file_access(project_dir)
    out.add(*format_file_access_section(workspace, symbols, label="workspace"))
    try:
        accepted, rejected = lookup(project_dir, mcp_config_path, env_vars)
    except Exception as exc:  # pylint: disable=broad-except
        # verify must not crash; the upstream message is credential-scrubbed
        out.add(Row("reference projects", symbols["failure"], str(exc), wrap=True))
        out.close()
        return []
    for name, path, _full in accepted:
        if not path.exists():
            out.add(Row(name, symbols["warning"], "path not found"))
            continue
        result = verify_file_access(path)
        out.add(*format_file_access_section(result, symbols, label=name))
    for label, reason in rejected:
        out.add(Row(label, symbols["failure"], f"rejected: {reason}"))
    out.close()
    return accepted
