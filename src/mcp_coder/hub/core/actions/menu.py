"""Global actions behind the Settings menu entries and the footer's config error.

``config_error_dialog`` only hands the current config error to its UI handler.
``repos`` has no side effects: it hands the repo settings dialog what only
the core action context has (every configured repo, hidden ones too, and
``--no-launch``). ``open_config`` is a no-op here: opening a file is a
desktop matter, done by its UI handler. ``run_verify`` runs
``mcp-coder verify`` in a subprocess on the action worker, so the hub
never imports ``cli``; its output is the payload, shown by the UI handler.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

from mcp_coder.utils.subprocess_runner import execute_command

from ..model import CONFIG_ERROR_ACTION, HubSnapshot, RepoName, RowView
from ..results import ActionResult
from .base import Action, ActionContext

VERIFY_TIMEOUT_SECONDS = 300
VERIFY_COMMAND = [sys.executable, "-m", "mcp_coder", "verify"]


@dataclass(frozen=True)
class ReposPayload:
    """What the repo settings dialog shows; ``repos`` lists shown and hidden repos."""

    repos: tuple[RepoName, ...]
    no_launch: bool
    snapshot: HubSnapshot


def _always(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool:
    """Return ``True``: a menu action always applies."""
    del row, repo, snapshot
    return True


def _repos(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Return the repo dialog's input; changes nothing.

    Returns:
        An ok result whose payload is a ``ReposPayload``.
    """
    del row
    payload = ReposPayload(
        repos=tuple(ref.name for ref in ctx.registry.refs),
        no_launch=ctx.options.no_launch,
        snapshot=ctx.snapshot,
    )
    return ActionResult(ok=True, payload=payload)


def _no_op(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Return an ok result; the UI handler of the action does the work.

    Returns:
        ``ActionResult(ok=True)``.
    """
    del ctx, row
    return ActionResult(ok=True)


def _config_error(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Return the current config error for the UI handler to show.

    Returns:
        An ok result whose payload is the snapshot's ``ConfigProblem``, or
        ``None`` when the error is gone.
    """
    del row
    return ActionResult(ok=True, payload=ctx.snapshot.config_error)


def _run_verify(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Run ``mcp-coder verify`` and return its combined output.

    Any exit code is ``ok``: the output is what the user wants to read.

    Returns:
        An ok result with stdout + stderr as payload, or a not-ok result
        without payload when verify timed out or failed to start.
    """
    del ctx, row
    res = execute_command(VERIFY_COMMAND, timeout_seconds=VERIFY_TIMEOUT_SECONDS)
    if res.timed_out:
        return ActionResult(
            ok=False, message=f"verify timed out after {VERIFY_TIMEOUT_SECONDS} s"
        )
    if res.execution_error:
        return ActionResult(
            ok=False, message=f"verify failed to start: {res.execution_error}"
        )
    return ActionResult(
        ok=True,
        message=f"verify exited with {res.return_code}",
        payload=res.stdout + res.stderr,
    )


REPOS = Action(
    id="repos",
    label="Repos…",
    order=30,
    scope="global",
    applies=_always,
    run=_repos,
)

OPEN_CONFIG = Action(
    id="open_config",
    label="Open config",
    order=40,
    scope="global",
    applies=_always,
    run=_no_op,
)

RUN_VERIFY = Action(
    id="run_verify",
    label="Run verify",
    order=50,
    scope="global",
    applies=_always,
    run=_run_verify,
)

CONFIG_ERROR = Action(
    id=CONFIG_ERROR_ACTION,
    label="Config error",
    order=55,
    scope="global",
    applies=_always,
    run=_config_error,
)
