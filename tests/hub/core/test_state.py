"""Tests for hub.core.state: ``EngineState`` merge, error marking and views."""

from __future__ import annotations

import dataclasses
from datetime import timedelta
from typing import Any

from mcp_coder.hub.core.memory import RowMemory
from mcp_coder.hub.core.model import Fact, PartKey, RepoName
from mcp_coder.hub.core.results import ActionResult, CycleResult, SourceResult
from mcp_coder.hub.core.state import EngineState
from tests.hub.builders import NOW, issue_facts, make_issue, make_registry

REGISTRY = make_registry("repo", "other")
KEY1 = ("owner/repo", 1)
KEY2 = ("owner/repo", 2)
OTHER1 = ("owner/other", 1)
G1: PartKey[int] = PartKey("g1")
G2: PartKey[int] = PartKey("g2")


def _merge(
    state: EngineState,
    producer: str | None,
    result: SourceResult | CycleResult | ActionResult,
    *,
    replace_globals: bool = False,
) -> None:
    state.merge(producer, result, registry=REGISTRY, replace_globals=replace_globals)


def test_row_facts_replaced_per_producer() -> None:
    state = EngineState(["a", "b"])
    _merge(state, "a", SourceResult(facts={KEY1: Fact(1, NOW), KEY2: Fact(2, NOW)}))
    _merge(state, "b", SourceResult(facts={KEY1: Fact("b", NOW)}))
    _merge(state, "a", SourceResult(facts={KEY2: Fact(3, NOW)}))
    view = state.view()
    assert view.row_facts["a"] == {KEY2: Fact(3, NOW)}
    assert view.row_facts["b"] == {KEY1: Fact("b", NOW)}


def test_source_globals_updated_cycle_globals_replaced() -> None:
    state = EngineState(["src"], ["cyc"])
    _merge(state, "src", SourceResult(global_facts={G1: Fact(1, NOW)}))
    _merge(state, "src", SourceResult(global_facts={G2: Fact(2, NOW)}))
    _merge(
        state, "cyc", CycleResult(global_facts={G1: Fact(1, NOW)}), replace_globals=True
    )
    _merge(
        state, "cyc", CycleResult(global_facts={G2: Fact(2, NOW)}), replace_globals=True
    )
    view = state.view()
    assert view.global_facts["src"] == {G1: Fact(1, NOW), G2: Fact(2, NOW)}
    assert view.global_facts["cyc"] == {G2: Fact(2, NOW)}


def test_newest_issue_wins() -> None:
    state = EngineState()
    newer = Fact(make_issue(1, title="newer"), NOW)
    older = Fact(make_issue(1, title="older"), NOW - timedelta(minutes=1))
    unknown = Fact(make_issue(1, title="unknown"), None)
    _merge(state, None, ActionResult(ok=True, issues={KEY1: newer}))
    _merge(state, "src", SourceResult(issues={KEY1: older}))
    _merge(state, "src", SourceResult(issues={KEY1: unknown}))
    assert state.view().issues[KEY1] is newer
    later = Fact(make_issue(1, title="later"), NOW + timedelta(minutes=1))
    _merge(state, "src", SourceResult(issues={KEY1: later}))
    assert state.view().issues[KEY1] is later


def test_repo_fetched_replaces_the_repos_issue_set() -> None:
    state = EngineState()
    _merge(state, "issue_cache", SourceResult(issues={**issue_facts(1, 2)}))
    _merge(
        state, "issue_cache", SourceResult(issues=issue_facts(1, repo="owner/other"))
    )
    _merge(
        state,
        "issue_cache",
        SourceResult(issues=issue_facts(1), repo_fetched={RepoName("repo"): NOW}),
    )
    view = state.view()
    assert set(view.issues) == {KEY1, OTHER1}
    assert view.repo_fetched == {"repo": NOW}


def test_repo_errors_keep_issues_with_error() -> None:
    state = EngineState()
    _merge(state, "issue_cache", SourceResult(issues=issue_facts(1, 2)))
    _merge(
        state,
        "issue_cache",
        SourceResult(repo_errors={RepoName("repo"): "config broken"}),
    )
    view = state.view()
    assert set(view.issues) == {KEY1, KEY2}
    assert all(f.error == "config broken" for f in view.issues.values())
    assert all(f.value is not None for f in view.issues.values())
    assert view.repo_errors == {"repo": "config broken"}
    _merge(
        state,
        "issue_cache",
        SourceResult(issues=issue_facts(1, 2), repo_fetched={RepoName("repo"): NOW}),
    )
    assert not state.view().repo_errors


def test_removed_issues_drop_issue_and_row_facts() -> None:
    state = EngineState()
    _merge(
        state,
        "src",
        SourceResult(issues=issue_facts(1, 2), facts={KEY1: Fact(1, NOW)}),
    )
    _merge(state, None, ActionResult(ok=True, removed_issues=frozenset({KEY1})))
    view = state.view()
    assert set(view.issues) == {KEY2}
    assert not view.row_facts["src"]


def test_memory_updates_applied() -> None:
    state = EngineState()
    _merge(
        state,
        None,
        ActionResult(
            ok=True,
            memory={KEY1: lambda m: dataclasses.replace(m, refreshed_at=NOW)},
        ),
    )
    _merge(
        state,
        "src",
        SourceResult(memory={KEY1: lambda m: dataclasses.replace(m, busy="x")}),
    )
    assert state.view().memory[KEY1] == RowMemory(refreshed_at=NOW, busy="x")


def test_action_merge_stores_no_producer_facts() -> None:
    state = EngineState()
    _merge(state, None, ActionResult(ok=True, issues=issue_facts(1)))
    view = state.view()
    assert not view.row_facts
    assert not view.global_facts


def test_mark_error_marks_producer_facts_and_owned_repo_issues() -> None:
    state = EngineState()
    _merge(
        state,
        "issue_cache",
        SourceResult(
            issues={**issue_facts(1), **issue_facts(1, repo="owner/other")},
            facts={KEY1: Fact("ic", NOW)},
            global_facts={G1: Fact(1, NOW)},
            repo_fetched={RepoName("repo"): NOW},
        ),
    )
    _merge(state, "other", SourceResult(facts={KEY1: Fact("o", NOW)}))
    state.mark_error("issue_cache", "rate limited")
    view = state.view()
    assert view.row_facts["issue_cache"][KEY1] == Fact("ic", NOW, "rate limited")
    assert view.global_facts["issue_cache"][G1] == Fact(1, NOW, "rate limited")
    marked = view.issues[KEY1]
    assert marked.error == "rate limited"
    assert marked.value is not None
    assert view.issues[OTHER1].error is None
    assert view.row_facts["other"][KEY1].error is None


def test_update_states_and_first_seen() -> None:
    state = EngineState(["src"], ["cyc"])
    state.update_source("src", running=True, last_started=NOW)
    state.update_cycle("cyc", last_error="boom")
    state.record_first_seen({KEY1: ("status-01:created", NOW)})
    view = state.view()
    assert view.sources["src"].running is True
    assert view.sources["src"].last_started == NOW
    assert view.cycles["cyc"].last_error == "boom"
    assert view.memory[KEY1].status_first_seen_at == ("status-01:created", NOW)


def test_row_memory_defaults() -> None:
    memory = RowMemory()
    assert memory.seen_active_open is False
    assert memory.last_pr_number is None


def test_record_seen_active_sets_flag_and_keeps_other_fields() -> None:
    state = EngineState()
    state.record_first_seen({KEY1: ("status-04:plan-review", NOW)})
    state.record_seen_active({KEY1})
    memory = state.view().memory[KEY1]
    assert memory.seen_active_open is True
    assert memory.status_first_seen_at == ("status-04:plan-review", NOW)
    state.record_seen_active([KEY1])
    assert state.view().memory[KEY1].seen_active_open is True
    assert KEY2 not in state.view().memory


def test_record_seen_active_empty_changes_nothing() -> None:
    state = EngineState()
    state.record_first_seen({KEY1: ("x", NOW)})
    before = state.view().memory
    state.record_seen_active(())
    assert state.view().memory == before


def test_view_is_a_copy() -> None:
    state = EngineState()
    _merge(
        state, "src", SourceResult(issues=issue_facts(1), facts={KEY1: Fact(1, NOW)})
    )
    view = state.view()
    _merge(state, "src", SourceResult(issues=issue_facts(2), facts={}))
    facts: Any = view.row_facts["src"]
    assert KEY1 in facts
    assert set(view.issues) == {KEY1}


def test_row_slot_sets_and_clears_busy() -> None:
    state = EngineState()
    state.record_first_seen({KEY1: ("x", NOW)})
    assert state.try_start_row(KEY1, "working") is True
    assert state.try_start_row(KEY1, "other") is False
    assert state.view().memory[KEY1].busy == "working"
    assert state.view().memory[KEY1].status_first_seen_at == ("x", NOW)
    assert state.busy_rows == {KEY1}
    state.finish_row(KEY1)
    state.finish_row(KEY1)
    assert state.view().memory[KEY1].busy is None
    assert not state.busy_rows
    assert state.try_start_row(KEY1, None) is True
    assert state.view().memory[KEY1].busy is None
    assert state.try_start_row(KEY1, None) is False


def test_repo_slot() -> None:
    state = EngineState()
    repo = RepoName("repo")
    assert state.try_start_repo(repo) is True
    assert state.try_start_repo(repo) is False
    assert state.try_start_repo(RepoName("other")) is True
    state.finish_repo(repo)
    state.finish_repo(repo)
    assert state.busy_repos == {RepoName("other")}
    assert state.try_start_repo(repo) is True
