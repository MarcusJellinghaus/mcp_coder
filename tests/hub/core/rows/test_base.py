"""Tests for hub.core.rows.base: the selector runner."""

from __future__ import annotations

from collections.abc import Mapping

from mcp_coder.hub.core.model import AssessContext, IssueKey, RowFacts, Scope
from mcp_coder.hub.core.rows.base import RowSelector, SelectFn, run_selectors
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.conftest import make_context, make_issue, make_row_facts

K1: IssueKey = ("owner/repo", 1)
K2: IssueKey = ("owner/repo", 2)
K3: IssueKey = ("owner/repo", 3)
UNCACHED: IssueKey = ("owner/repo", 99)

ISSUES: dict[IssueKey, IssueData] = {key: make_issue(key[1]) for key in (K1, K2, K3)}
FACTS: dict[IssueKey, RowFacts] = {
    key: make_row_facts(issue) for key, issue in ISSUES.items()
}

Call = tuple[str, dict[str, frozenset[IssueKey]], AssessContext]


def _selector(
    name: str,
    order: int,
    scopes: set[Scope],
    keys: set[IssueKey],
    calls: list[Call],
) -> RowSelector:
    def select(
        _issues: Mapping[IssueKey, IssueData],
        _facts: Mapping[IssueKey, RowFacts],
        selected: Mapping[str, frozenset[IssueKey]],
        ctx: AssessContext,
    ) -> set[IssueKey]:
        calls.append((name, dict(selected), ctx))
        return set(keys)

    fn: SelectFn = select
    return RowSelector(name=name, order=order, scopes=frozenset(scopes), select=fn)


def test_only_selectors_of_the_scope_run_in_order() -> None:
    calls: list[Call] = []
    selectors = [
        _selector("late", 30, {"all"}, {K3}, calls),
        _selector("groups_only", 5, {"groups"}, {K1}, calls),
        _selector("early", 10, {"active", "all"}, {K1}, calls),
    ]
    ctx = make_context()
    result = run_selectors(selectors, "all", ISSUES, FACTS, ctx)
    assert [name for name, _, _ in calls] == ["early", "late"]
    assert result == {K1: ("early",), K3: ("late",)}

    calls.clear()
    assert run_selectors(selectors, "active", ISSUES, FACTS, ctx) == {K1: ("early",)}
    assert [name for name, _, _ in calls] == ["early"]


def test_later_selector_receives_earlier_picks_and_context() -> None:
    calls: list[Call] = []
    selectors = [
        _selector("third", 3, {"all"}, set(), calls),
        _selector("first", 1, {"all"}, {K1, K2}, calls),
        _selector("second", 2, {"all"}, {K2}, calls),
    ]
    ctx = make_context()
    run_selectors(selectors, "all", ISSUES, FACTS, ctx)
    assert calls[0][1] == {}
    assert calls[1][1] == {"first": frozenset({K1, K2})}
    assert calls[2][1] == {"first": frozenset({K1, K2}), "second": frozenset({K2})}
    assert list(calls[2][1]) == ["first", "second"]
    assert all(call_ctx is ctx for _, _, call_ctx in calls)


def test_keys_without_cached_issue_are_dropped() -> None:
    calls: list[Call] = []
    selectors = [
        _selector("first", 1, {"all"}, {K1, UNCACHED}, calls),
        _selector("second", 2, {"all"}, set(), calls),
    ]
    result = run_selectors(selectors, "all", ISSUES, FACTS, make_context())
    assert result == {K1: ("first",)}
    assert calls[1][1] == {"first": frozenset({K1})}


def test_selected_by_lists_every_picking_selector() -> None:
    calls: list[Call] = []
    selectors = [
        _selector("all_open", 20, {"all"}, {K1, K2, K3}, calls),
        _selector("active", 10, {"active", "all"}, {K2}, calls),
    ]
    result = run_selectors(selectors, "all", ISSUES, FACTS, make_context())
    assert result == {
        K1: ("all_open",),
        K2: ("active", "all_open"),
        K3: ("all_open",),
    }


def test_no_selectors() -> None:
    assert run_selectors([], "active", ISSUES, FACTS, make_context()) == {}
