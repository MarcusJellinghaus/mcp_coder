"""Tests for hub.core.actions.dependency_chart: the row action ``dependency_chart``."""

from __future__ import annotations

from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest

from mcp_coder.hub.core.actions import ACTIONS
from mcp_coder.hub.core.actions import dependency_chart as action_module
from mcp_coder.hub.core.actions.base import ActionContext
from mcp_coder.hub.core.actions.dependency_chart import DEPENDENCY_CHART
from mcp_coder.hub.core.actions.issue_history import HISTORY
from mcp_coder.hub.core.dependency_chart import DONE_TITLES, ChartItem, ChartPayload
from mcp_coder.hub.core.links import build_links, build_work_groups
from mcp_coder.hub.core.links_work_order import build_work_order
from mcp_coder.hub.core.model import HubSnapshot, IssueKey
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.settings import Settings
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.builders import (
    NOW,
    make_catalogue,
    make_registry,
    make_row,
    make_snapshot,
)
from tests.hub.builders import make_linked_issue as issue
from tests.hub.builders import make_ref as ref

R = "owner/repo"


class FakeIssueManager:
    """Stands in for ``IssueManager``: returns ``subs`` and records each call."""

    subs: list[SimpleNamespace] = []
    error: Exception | None = None
    calls: list[tuple[str, int, int]] = []

    def __init__(self, repo_url: str) -> None:
        self.repo_url = repo_url

    def list_sub_issues(
        self, parent_number: int, max_results: int = 30
    ) -> list[SimpleNamespace]:
        FakeIssueManager.calls.append((self.repo_url, parent_number, max_results))
        if FakeIssueManager.error is not None:
            raise FakeIssueManager.error
        return FakeIssueManager.subs


def _sub(number: int, title: str) -> SimpleNamespace:
    return SimpleNamespace(
        number=number, title=title, html_url=f"https://github.com/{R}/issues/{number}"
    )


@pytest.fixture(autouse=True)
def _fixture_catalogue(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the action against the fixture catalogue, not the bundled one."""
    monkeypatch.setattr(action_module, "load_label_catalogue", make_catalogue)


@pytest.fixture(autouse=True)
def _fake_github(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Replace ``IssueManager`` by a fake returning no sub-issues; clear ``DONE_TITLES``."""
    monkeypatch.setattr(FakeIssueManager, "subs", [])
    monkeypatch.setattr(FakeIssueManager, "error", None)
    monkeypatch.setattr(FakeIssueManager, "calls", [])
    monkeypatch.setattr(action_module, "IssueManager", FakeIssueManager)
    DONE_TITLES.clear()
    yield
    DONE_TITLES.clear()


def _snapshot(*items: tuple[IssueKey, IssueData], **overrides: Any) -> HubSnapshot:
    issues = dict(items)
    links = build_links(
        [build_work_groups, build_work_order],
        issues,
        make_catalogue(),
        make_registry("repo"),
    )
    return make_snapshot(issues=issues, links=links, **overrides)


def _epic_with_done_child(**overrides: Any) -> HubSnapshot:
    """Epic 10 over the chain 1 -> 2 and the uncached closed sub-issue 7."""
    return _snapshot(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2), ref(R, 7, state="closed")]),
        issue(R, 1),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        **overrides,
    )


def _done_item(payload: object) -> ChartItem:
    assert isinstance(payload, ChartPayload)
    (item,) = [item for item in payload.items if item.done]
    return item


def _chain() -> HubSnapshot:
    """Epic 10 over the chain 1 -> 2, plus the standalone issue 5."""
    return _snapshot(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2)]),
        issue(R, 1),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        issue(R, 5),
    )


def _ctx(snapshot: HubSnapshot) -> ActionContext:
    return ActionContext(
        options=HubOptions(),
        settings=Settings({}),
        registry=make_registry("repo"),
        snapshot=snapshot,
        repo=None,
    )


def test_dependency_chart_is_registered_after_history() -> None:
    assert ACTIONS[-1] is DEPENDENCY_CHART
    assert ACTIONS[-2] is HISTORY
    assert DEPENDENCY_CHART.id == "dependency_chart"
    assert DEPENDENCY_CHART.label == "Dependency chart"
    assert DEPENDENCY_CHART.order == 140
    assert DEPENDENCY_CHART.scope == "row"
    assert DEPENDENCY_CHART.busy_label is None


@pytest.mark.parametrize(
    ("number", "kind", "expected"),
    [
        pytest.param(1, "issue", True, id="chained-issue"),
        pytest.param(2, "issue", True, id="blocked-issue"),
        pytest.param(10, "issue", True, id="parent-row"),
        pytest.param(5, "issue", False, id="standalone-issue"),
        pytest.param(1, "pr", False, id="pr-row"),
    ],
)
def test_applies(number: int, kind: str, expected: bool) -> None:
    row = make_row(key=(R, number), kind=kind)
    assert DEPENDENCY_CHART.applies(row, None, _chain()) is expected


def test_does_not_apply_without_row() -> None:
    assert DEPENDENCY_CHART.applies(None, None, _chain()) is False


def test_does_not_apply_to_a_group_with_one_node() -> None:
    snapshot = _snapshot(issue(R, 10, sub_issues=[ref(R, 1)]), issue(R, 1))
    for number in (1, 10):
        row = make_row(key=(R, number))
        assert DEPENDENCY_CHART.applies(row, None, snapshot) is False


def test_run_returns_the_chart_anchored_on_the_row() -> None:
    result = DEPENDENCY_CHART.run(_ctx(_chain()), make_row(key=(R, 2)))

    assert result.ok is True
    assert isinstance(result.payload, ChartPayload)
    assert result.payload.anchor == (R, 2)
    assert result.payload.group == (R, 10)
    assert not result.issues
    assert not result.memory


def test_run_without_row_fails() -> None:
    result = DEPENDENCY_CHART.run(_ctx(_chain()), None)

    assert result.ok is False
    assert result.message == "issue not listed"


def test_run_on_a_group_no_longer_chartable_fails() -> None:
    result = DEPENDENCY_CHART.run(_ctx(_chain()), make_row(key=(R, 5)))

    assert result.ok is False
    assert result.message == "no dependency chain in this group"
    assert result.payload is None


def test_run_fetches_the_titles_of_closed_sub_issues() -> None:
    FakeIssueManager.subs = [_sub(1, "One"), _sub(2, "Two"), _sub(7, "Seven")]

    result = DEPENDENCY_CHART.run(_ctx(_epic_with_done_child()), make_row(key=(R, 2)))

    assert result.ok is True
    assert not result.issues
    assert _done_item(result.payload).key == (R, 7)
    assert _done_item(result.payload).title == "Seven"
    assert FakeIssueManager.calls == [(f"https://github.com/{R}", 10, 100)]
    assert DONE_TITLES[(R, 7)] == "Seven"


def test_run_makes_no_request_while_polls_are_paused() -> None:
    FakeIssueManager.subs = [_sub(7, "Seven")]
    snapshot = _epic_with_done_child(paused_until=NOW)

    result = DEPENDENCY_CHART.run(_ctx(snapshot), make_row(key=(R, 2)))

    assert result.ok is True
    assert not FakeIssueManager.calls
    assert _done_item(result.payload).title == ""


def test_run_survives_a_failed_title_fetch() -> None:
    FakeIssueManager.error = RuntimeError("boom")

    result = DEPENDENCY_CHART.run(_ctx(_epic_with_done_child()), make_row(key=(R, 2)))

    assert result.ok is True
    assert len(FakeIssueManager.calls) == 1
    assert _done_item(result.payload).title == ""


def test_run_without_an_epic_with_sub_issues_makes_no_request() -> None:
    snapshot = _snapshot(
        issue(R, 1, parent=(R, 10)),
        issue(R, 2, parent=(R, 10), blocked_by=[ref(R, 1)]),
        issue(R, 10),
    )

    result = DEPENDENCY_CHART.run(_ctx(snapshot), make_row(key=(R, 2)))

    assert result.ok is True
    assert not FakeIssueManager.calls
