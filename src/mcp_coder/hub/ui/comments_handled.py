"""Mark comments handled on the UI side: store the PR's handled watermark.

``mark_comments_handled`` is a no-op in the core (an action cannot write
settings); this handler writes the watermark to ``hub.json`` through the
engine's store once the action ran ok, then re-runs ``pr_health``. Nothing is
written to GitHub; the watermark takes effect on the next ``pr_health`` run.
Qt-free.
"""

from __future__ import annotations

from mcp_coder.hub.core.model import IssueKey, RepoName
from mcp_coder.hub.core.rate_budget import utc_now
from mcp_coder.hub.core.results import ActionResult
from mcp_coder.hub.core.sources.open_prs import (
    COMMENTS_HANDLED_KEY,
    mark_comments_handled,
)
from mcp_coder.hub.core.sources.pr_health import SOURCE_NAME as PR_HEALTH

from .base import HubEngineLike, RunAction

__all__ = ["mark_comments_handled_handler"]


def mark_comments_handled_handler(
    result: ActionResult,
    key: IssueKey | None,
    repo: RepoName | None,
    engine: HubEngineLike,
    run_action: RunAction,
) -> None:
    """Store now as the PR's handled watermark and re-run ``pr_health``.

    A failed run (e.g. the row is busy) or a missing key changes nothing.
    Written first and without the change callback (a watermark needs no
    ``issue_cache`` refresh), so the ``pr_health`` run sees it.
    """
    del repo, run_action
    if not result.ok or key is None:
        return
    now = utc_now()
    engine.settings.update(
        COMMENTS_HANDLED_KEY,
        lambda old: mark_comments_handled(old, key, now),
        notify=False,
    )
    engine.refresh(PR_HEALTH)
