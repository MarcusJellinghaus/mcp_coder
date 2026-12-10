"""Local favourites on the UI side: the row-action handler.

``add_favourite`` / ``remove_favourite`` are no-ops in the core (an action
cannot write settings); their shared handler here writes the local list
through the engine once the action ran ok.
"""

from __future__ import annotations

from mcp_coder.hub.core.model import IssueKey, RepoName
from mcp_coder.hub.core.results import ActionResult

from .base import HubEngineLike, RunAction

__all__ = ["set_favourite_handler"]


def set_favourite_handler(  # pylint: disable=too-many-arguments
    result: ActionResult,
    key: IssueKey | None,
    repo: RepoName | None,
    engine: HubEngineLike,
    run_action: RunAction,
    *,
    on: bool,
) -> None:
    """Add (``on``) or remove the row's local favourite after an ok run.

    A failed run (e.g. the row is busy) or a missing key changes nothing.
    The engine's future is not awaited: its publish updates the tree.
    """
    del repo, run_action
    if not result.ok or key is None:
        return
    engine.set_local_favourite(key, on)
