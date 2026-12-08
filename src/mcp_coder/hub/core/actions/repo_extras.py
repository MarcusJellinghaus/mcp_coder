"""Repo actions of the repo settings dialog: ``open_repo_session``, ``verify_repo``.

Both act on the repo's folder (D-19): the ``local_path`` clone of the repo's
``[coordinator.repos.<name>]`` section, else ``<workspace_base>/<name>_repo``.
A ``local_path`` clone is only opened; ``mcp-coder verify`` never runs in it,
because verify starts Claude and writes a smoke-test file under ``.scratch/``.
Registry and config are read at run time: the dialog's snapshot is frozen.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from mcp_coder.utils.subprocess_runner import execute_command
from mcp_coder.utils.user_config import get_config_values
from mcp_coder.workflows.vscodeclaude.config import (
    load_repo_vscodeclaude_config,
    load_vscodeclaude_config,
)
from mcp_coder.workflows.vscodeclaude.repo_session import (
    get_repo_folder_path,
    open_local_clone,
    prepare_and_launch_repo_session,
)

from ..model import HubSnapshot, RepoName, RowView
from ..repos import RepoRef
from ..results import ActionResult
from .base import Action, ActionContext
from .menu import VERIFY_COMMAND, VERIFY_TIMEOUT_SECONDS

LOCAL_PATH_VERIFY_REASON = (
    "Verify is off for local_path: mcp-coder verify starts Claude and "
    "writes a smoke-test file under .scratch/"
)
OPEN_SESSION_FIRST = "Open session first"


@dataclass(frozen=True)
class RepoFolder:
    """The folder a repo action works in."""

    path: Path
    local: bool
    """``True`` = the user's ``local_path`` clone (open-only)."""


def resolve_repo_folder(repo: RepoName, local_path: Path | None) -> RepoFolder | str:
    """Return the repo's folder, or why it has none.

    Never raises for a missing ``workspace_base``: the config error is the
    reason.

    Returns:
        The ``local_path`` clone when set, else the standard repo-session
        folder; the ``load_vscodeclaude_config`` error message without either.
    """
    if local_path is not None:
        return RepoFolder(path=local_path, local=True)
    try:
        base = load_vscodeclaude_config()["workspace_base"]
    except ValueError as exc:
        return str(exc)
    return RepoFolder(path=get_repo_folder_path(base, repo), local=False)


def _configured_folder(repo: RepoName) -> RepoFolder | str:
    """Resolve the folder from the repo's config.toml section.

    Returns:
        What ``resolve_repo_folder`` returns for the section's ``local_path``.
    """
    section = f"coordinator.repos.{repo}"
    raw = get_config_values([(section, "local_path", None)])[(section, "local_path")]
    local_path = Path(raw) if isinstance(raw, str) and raw else None
    return resolve_repo_folder(repo, local_path)


def open_repo_session_disabled(repo: RepoName) -> str | None:
    """Return why Open session is off for ``repo``; never raises.

    Returns:
        The reason, or ``None`` when the repo has a folder.
    """
    try:
        folder = _configured_folder(repo)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        return str(exc)
    return folder if isinstance(folder, str) else None


def verify_repo_disabled(repo: RepoName) -> str | None:
    """Return why Verify is off for ``repo``; never raises.

    Returns:
        The reason (``LOCAL_PATH_VERIFY_REASON`` for a ``local_path`` clone),
        or ``None`` when the repo has a standard folder.
    """
    try:
        folder = _configured_folder(repo)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        return str(exc)
    if isinstance(folder, str):
        return folder
    return LOCAL_PATH_VERIFY_REASON if folder.local else None


def _repo_given(
    row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot
) -> bool:
    """Return whether a target repo is given."""
    del row, snapshot
    return repo is not None


def _target(ctx: ActionContext) -> tuple[RepoFolder, RepoRef] | str:
    """Return the target repo's folder and ref, or why there is none."""
    ref = ctx.registry.by_name(ctx.repo) if ctx.repo is not None else None
    if ref is None:
        return "unknown repo"
    folder = resolve_repo_folder(ref.name, ref.local_path)
    if isinstance(folder, str):
        return folder
    return folder, ref


def _open_run(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Open the repo's folder: VS Code only for ``local_path``, else a repo session.

    Exceptions of the launch propagate; the engine turns them into ``ok=False``.

    Returns:
        ``ok=True`` once VS Code was started; ``ok=False`` with ``--no-launch``
        or without a folder.
    """
    del row
    if ctx.options.no_launch:
        return ActionResult(ok=False, message="--no-launch: no session opened")
    target = _target(ctx)
    if isinstance(target, str):
        return ActionResult(ok=False, message=target)
    folder, ref = target
    if folder.local:
        open_local_clone(folder.path)
    else:
        prepare_and_launch_repo_session(
            folder.path, ref.repo_url, load_repo_vscodeclaude_config(ref.name)
        )
    return ActionResult(ok=True, message=f"opened {folder.path}")


def _verify_run(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Run ``mcp-coder verify`` in the repo's standard folder.

    Returns:
        ``ok`` = exit code 0, with stdout + stderr as payload; ``ok=False``
        without payload for a ``local_path`` clone, a missing folder, a
        timeout or a start failure.
    """
    del row
    target = _target(ctx)
    if isinstance(target, str):
        return ActionResult(ok=False, message=target)
    folder = target[0]
    if folder.local:
        return ActionResult(ok=False, message=LOCAL_PATH_VERIFY_REASON)
    if not folder.path.is_dir():
        return ActionResult(ok=False, message=OPEN_SESSION_FIRST)
    path = str(folder.path)
    res = execute_command(
        [*VERIFY_COMMAND, "--project-dir", path],
        cwd=path,
        timeout_seconds=VERIFY_TIMEOUT_SECONDS,
    )
    if res.timed_out:
        return ActionResult(
            ok=False, message=f"verify timed out after {VERIFY_TIMEOUT_SECONDS} s"
        )
    if res.execution_error:
        return ActionResult(
            ok=False, message=f"verify failed to start: {res.execution_error}"
        )
    return ActionResult(
        ok=res.return_code == 0,
        message=f"verify {target[1].name}: exit {res.return_code}",
        payload=res.stdout + res.stderr,
    )


OPEN_REPO_SESSION = Action(
    id="open_repo_session",
    label="Open session",
    order=200,
    scope="repo",
    applies=_repo_given,
    run=_open_run,
    long_running=True,
)

VERIFY_REPO = Action(
    id="verify_repo",
    label="Verify",
    order=210,
    scope="repo",
    applies=_repo_given,
    run=_verify_run,
    long_running=True,
)
