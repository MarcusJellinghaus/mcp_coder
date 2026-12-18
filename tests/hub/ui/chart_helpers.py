"""Payload and dialog builders shared by the chart dialog tests.

No PySide6 import at module level: the test modules skip where Qt is not
installed, so ``hub.ui`` is imported inside ``open_dialog``.
"""

from __future__ import annotations

from typing import Any

from mcp_coder.hub.core.dependency_chart import ChartPayload, chart_payload
from mcp_coder.hub.core.links import build_links, build_work_groups
from mcp_coder.hub.core.links_work_order import build_work_order
from mcp_coder.hub.core.model import HubSnapshot, IssueKey
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.builders import make_catalogue, make_registry, make_snapshot
from tests.hub.builders import make_linked_issue as issue
from tests.hub.builders import make_ref as ref

R = "owner/repo"


def chart_snapshot(*items: tuple[IssueKey, IssueData]) -> HubSnapshot:
    """A snapshot over ``items`` with work-group and work-order links built."""
    issues = dict(items)
    links = build_links(
        [build_work_groups, build_work_order],
        issues,
        make_catalogue(),
        make_registry("repo"),
    )
    return make_snapshot(issues=issues, links=links)


def chart(*items: tuple[IssueKey, IssueData]) -> ChartPayload:
    """The chart payload anchored on the first of ``items``."""
    payload = chart_payload(chart_snapshot(*items), [items[0][0]], make_catalogue())
    assert payload is not None
    return payload


def chain(*extra: tuple[IssueKey, IssueData]) -> ChartPayload:
    """Epic 10 over the chain 1 -> 2 -> 3 plus ``extra`` children."""
    kids = [ref(R, 1), ref(R, 2), ref(R, 3)] + [ref(key[0], key[1]) for key, _ in extra]
    return chart(
        issue(R, 10, sub_issues=kids),
        issue(R, 1),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        issue(R, 3, blocked_by=[ref(R, 2)]),
        *extra,
    )


def open_dialog(qtbot: Any, payload: ChartPayload, parent: Any = None) -> Any:
    """A ``ChartDialog`` over ``payload``; owned by ``qtbot`` when unparented."""
    from mcp_coder.hub.ui.chart_dialog import ChartDialog

    dialog = ChartDialog(payload, parent)
    if parent is None:
        qtbot.addWidget(dialog)
    return dialog
