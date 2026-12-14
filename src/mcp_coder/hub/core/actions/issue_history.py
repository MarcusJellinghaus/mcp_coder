"""Row action ``history``: the issue timeline of one issue."""

from __future__ import annotations

from mcp_coder.services.issue_timeline import load as timeline_load

from ..model import HubSnapshot, RepoName, RowView
from ..rate_budget import utc_now
from ..results import ActionResult
from .base import Action, ActionContext


def _issue_row(
    row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot
) -> bool:
    """Return whether the row is an issue row; ``run`` guards a missing row."""
    del repo, snapshot
    return row is None or row.kind == "issue"


def _history(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Load the row's issue timeline from GitHub and Jenkins.

    Nothing is merged into the snapshot or cached; the front end shows the
    payload. A failing part is reported inside the timeline, so the result
    stays ok even when both parts failed. ``load_timeline`` is called through
    its module so tests can patch it.

    Returns:
        An ok result carrying the ``IssueTimeline``, or a not-ok result when
        there is no row or its repo is not configured.
    """
    if row is None:
        return ActionResult(ok=False, message="issue not listed")
    ref = ctx.registry.by_name(row.repo_name)
    if ref is None:
        return ActionResult(ok=False, message=f"repo {row.repo_name} not configured")
    timeline = timeline_load.load_timeline(
        ref.name,
        ref.repo_url,
        ref.executor_job_path,
        row.key[1],
        ctx.snapshot.paused_until,
        utc_now(),
    )
    return ActionResult(ok=True, payload=timeline)


HISTORY = Action(
    id="history",
    label="History",
    order=130,
    scope="row",
    applies=_issue_row,
    run=_history,
    busy_label="loading history…",
    long_running=True,
)
