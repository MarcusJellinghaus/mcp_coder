"""Row action ``dependency_chart``: the row's work group as a dependency chart."""

from __future__ import annotations

import logging
from collections.abc import Sequence

from mcp_coder.config.label_config import load_label_catalogue
from mcp_coder.mcp_workspace_github import IssueManager

from ..dependency_chart import DONE_TITLES, chart_payload
from ..model import HubSnapshot, IssueKey, RepoName, RowView
from ..results import ActionResult
from .base import Action, ActionContext

logger = logging.getLogger(__name__)

_SUB_ISSUE_LIMIT = 100


def _applies(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool:
    """Return whether the row is an issue row whose work group has a ranked member.

    ``build_work_order`` ranks only groups with at least two nodes, so one
    ranked member is enough. A parent row has no rank of its own but shares
    its group with ranked members.
    """
    del repo
    if row is None or row.kind != "issue":
        return False
    links = snapshot.links
    group = links.components.get(row.key)
    return group is not None and any(
        links.components.get(key) == group for key in links.work_order
    )


def _load_done_titles(ctx: ActionContext, epics: Sequence[IssueKey]) -> None:
    """Merge the sub-issue titles of ``epics`` into ``DONE_TITLES``; no request while paused.

    One ``list_sub_issues`` call per epic. A failure is logged and ends the
    loading: done rows then show ``#N`` without a title.
    """
    if ctx.snapshot.paused_until is not None or not epics:
        return
    found: dict[IssueKey, str] = {}
    try:
        for epic in epics:
            repo = ctx.registry.by_full_name(epic[0])
            if repo is None:
                continue
            issue = ctx.snapshot.issues[epic]
            limit = max(
                _SUB_ISSUE_LIMIT,
                issue.get("sub_issues_total") or 0,
                len(issue.get("sub_issues") or []),
            )
            manager = IssueManager(repo_url=repo.repo_url)
            for sub in manager.list_sub_issues(epic[1], max_results=limit) or []:
                # The key comes from html_url: reading sub.repository can
                # cost another request.
                full = sub.html_url.removeprefix("https://github.com/")
                full = full.split("/issues/")[0]
                key = ctx.registry.canonical_key(full, sub.number) or (
                    full,
                    sub.number,
                )
                found[key] = sub.title
    except Exception:  # pylint: disable=broad-exception-caught
        # A failed fetch only drops titles: the chart still opens.
        logger.warning("Loading the sub-issue titles failed", exc_info=True)
    DONE_TITLES.update(found)


def _chart(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Return the row's dependency chart, with the titles of its done items.

    The payload comes from the snapshot's links and issues. The titles of
    closed sub-issues come from GitHub: per open epic with known sub-issues,
    one parent-issue fetch plus one sub-issue request per page (30 per page,
    so 100 sub-issues take 4 pages); the repository lookup is cached. No
    request while the rate limit pauses polls; a failed request only drops
    titles.

    Returns:
        An ok result carrying the ``ChartPayload``, or a not-ok result when
        there is no row or the row's group has no dependency chain.
    """
    if row is None:
        return ActionResult(ok=False, message="issue not listed")
    catalogue = load_label_catalogue()
    payload = chart_payload(ctx.snapshot, (row.key,), catalogue, DONE_TITLES)
    if payload is None:
        return ActionResult(ok=False, message="no dependency chain in this group")
    links, issues = ctx.snapshot.links, ctx.snapshot.issues
    epics = [
        key
        for key in payload.members
        if key in links.is_parent
        and key in issues
        and issues[key].get("sub_issues") is not None
    ]
    _load_done_titles(ctx, epics)
    payload = chart_payload(ctx.snapshot, (row.key,), catalogue, DONE_TITLES)
    if payload is None:
        return ActionResult(ok=False, message="no dependency chain in this group")
    return ActionResult(ok=True, payload=payload)


DEPENDENCY_CHART = Action(
    id="dependency_chart",
    label="Dependency chart",
    order=140,
    scope="row",
    applies=_applies,
    run=_chart,
    busy_label=None,
)
