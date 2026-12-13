"""Row action ``dependency_chart``: the row's work group as a dependency chart."""

from __future__ import annotations

from ..dependency_chart import chart_payload
from ..labels import load_label_catalogue
from ..model import HubSnapshot, RepoName, RowView
from ..results import ActionResult
from .base import Action, ActionContext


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


def _chart(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Return the row's dependency chart from the snapshot.

    No GitHub or Jenkins request: the payload is computed from the
    snapshot's links and issues only.

    Returns:
        An ok result carrying the ``ChartPayload``, or a not-ok result when
        there is no row or the row's group has no dependency chain.
    """
    if row is None:
        return ActionResult(ok=False, message="issue not listed")
    payload = chart_payload(ctx.snapshot, (row.key,), load_label_catalogue())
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
