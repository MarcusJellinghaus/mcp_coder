"""Row actions ``ask_dependabot_rebase`` / ``ask_dependabot_recreate``.

Menu only, on PR rows whose author login is ``dependabot[bot]``. ``run`` posts
an ``@dependabot rebase|recreate`` comment on the PR; the hub never pushes to
the branch. No refresh is requested: dependabot may ignore the command (it
only obeys users with write access), and its own push shows on the next
``pr_health`` poll.
"""

from __future__ import annotations

import logging

from mcp_coder.mcp_workspace_github import IssueManager

from ..assess.pr_cell import PR_CELL, PR_NO_LAUNCH, PrCell
from ..model import HubSnapshot, RepoName, RowView
from ..pr_rows import PR_AUTHOR
from ..results import ActionResult
from .base import Action, ActionContext

logger = logging.getLogger(__name__)

DEPENDABOT_LOGIN = "dependabot[bot]"

RECREATE_CONFIRM = (
    "Dependabot rebuilds PR #{number} from scratch and drops any commits "
    "others pushed to it."
)

_REBASE_STATES = frozenset({"dirty", "behind"})
"""GitHub ``mergeable_state`` values a rebase can fix."""


def _dependabot_cell(row: RowView | None) -> PrCell | None:
    """Return the PR cell of a dependabot PR row that may be acted on, else ``None``."""
    if row is None or row.kind != "pr":
        return None
    author = row.cells.get(PR_AUTHOR) or ""
    if author.casefold() != DEPENDABOT_LOGIN:
        return None
    if row.cells.get(PR_NO_LAUNCH) is not False:
        return None
    cell = row.cells.get(PR_CELL)
    if cell is None or cell.number is None:
        return None
    return cell


def _applies_rebase(
    row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot
) -> bool:
    """Return whether the dependabot PR has conflicts or is behind its base."""
    del repo, snapshot
    cell = _dependabot_cell(row)
    return cell is not None and cell.mergeable_state in _REBASE_STATES


def _applies_recreate(
    row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot
) -> bool:
    """Return whether the row is a dependabot PR row."""
    del repo, snapshot
    return _dependabot_cell(row) is not None


def _confirm_recreate(row: RowView | None) -> str | None:
    """Return the confirm text naming the PR; ``None`` without a dependabot PR."""
    cell = _dependabot_cell(row)
    if cell is None:
        return None
    return RECREATE_CONFIRM.format(number=cell.number)


def _ask(ctx: ActionContext, row: RowView | None, command: str) -> ActionResult:
    """Post ``@dependabot <command>`` on the row's PR.

    Returns:
        ``ok=True`` once the comment is posted; otherwise ``ok=False`` with
        the reason. Never requests a refresh.
    """
    if ctx.options.no_launch:
        return ActionResult(ok=False, message="ask dependabot disabled (--no-launch)")
    cell = _dependabot_cell(row)
    ref = ctx.registry.by_full_name(row.key[0]) if row is not None else None
    if row is None or cell is None or cell.number is None or ref is None:
        return ActionResult(ok=False, message="nothing to ask")
    number = cell.number
    try:
        comment = IssueManager(repo_url=ref.repo_url).add_comment(
            number, f"@dependabot {command}"
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning(
            "Hub dependabot: %s on PR #%d of %s failed: %s",
            command,
            number,
            ref.full_name,
            exc,
        )
        return ActionResult(ok=False, message=f"ask dependabot error: {exc}")
    # ``add_comment`` returns id 0 on an error it swallowed, and an empty dict
    # when the repository is unavailable.
    if not comment.get("id"):
        return ActionResult(ok=False, message="ask dependabot failed — see hub.log")
    logger.info(
        "Hub dependabot: asked to %s PR #%d of %s", command, number, ref.full_name
    )
    return ActionResult(ok=True, message=f"asked dependabot to {command}")


def _run_rebase(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Ask dependabot to rebase the row's PR.

    Returns:
        The result of ``_ask`` with ``rebase``.
    """
    return _ask(ctx, row, "rebase")


def _run_recreate(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Ask dependabot to recreate the row's PR.

    Returns:
        The result of ``_ask`` with ``recreate``.
    """
    return _ask(ctx, row, "recreate")


ASK_DEPENDABOT_REBASE = Action(
    id="ask_dependabot_rebase",
    label="Ask dependabot to rebase",
    order=72,
    scope="row",
    applies=_applies_rebase,
    run=_run_rebase,
    busy_label="asking dependabot…",
)

ASK_DEPENDABOT_RECREATE = Action(
    id="ask_dependabot_recreate",
    label="Ask dependabot to recreate",
    order=73,
    scope="row",
    applies=_applies_recreate,
    run=_run_recreate,
    confirm=_confirm_recreate,
    busy_label="asking dependabot…",
)
