"""Tests for the footer-only publish path of hub.core.publish and ``next_stale_at``."""

from __future__ import annotations

import dataclasses
from datetime import timedelta
from pathlib import Path
from typing import Any

from mcp_coder.hub.core import assess, footer, groups, links, rows
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.footer.base import FooterSegment
from mcp_coder.hub.core.groups import FlatGrouper
from mcp_coder.hub.core.model import (
    Fact,
    FooterItem,
    IssueKey,
    PartKey,
    RepoName,
    SourceState,
)
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.publish import (
    FULL_BUILD_FLOOR,
    STATUS_ROWS,
    FullBuild,
    PublishInputs,
    Registries,
    build_snapshot,
    footer_snapshot,
    full_build,
    rows_reusable,
)
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.settings import Settings, SettingsLoadProblem
from mcp_coder.hub.core.sources.cpu import CPU
from mcp_coder.hub.core.sources.cpu import SOURCE_NAME as CPU_SOURCE
from mcp_coder.hub.core.sources.issue_cache import ME
from mcp_coder.hub.core.sources.issue_cache import SOURCE_NAME as ISSUE_CACHE
from mcp_coder.hub.core.staleness import next_stale_at
from mcp_coder.hub.core.state import StateView
from mcp_coder.hub.core.view_modes import VIEW_MODES
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.builders import NOW, make_issue, make_registry, select_all
from tests.hub.catalogue_config import CATALOGUE_CONFIG

MINUTE = timedelta(minutes=1)
SECONDS_3 = timedelta(seconds=3)
REGISTRY = make_registry("repo")
STATUS_NAMES = [label["name"] for label in CATALOGUE_CONFIG["workflow_labels"]]
G1: PartKey[int] = PartKey("g1")


def _issues(
    count: int, repo: str = "owner/repo", at: Any = NOW
) -> dict[IssueKey, Fact[IssueData]]:
    return {
        (repo, n): Fact(
            make_issue(n, repo=repo, labels=[STATUS_NAMES[n % len(STATUS_NAMES)]]), at
        )
        for n in range(1, count + 1)
    }


def _view(**overrides: Any) -> StateView:
    values: dict[str, Any] = {
        "issues": _issues(3),
        "row_facts": {},
        "global_facts": {},
        "memory": {},
        "sources": {},
        "cycles": {},
        "repo_fetched": {},
        "repo_errors": {},
    }
    values.update(overrides)
    return StateView(**values)


def _inputs(state: StateView, **overrides: Any) -> PublishInputs:
    values: dict[str, Any] = {
        "state": state,
        "registry": REGISTRY,
        "config_error": None,
        "settings": Settings({"view_mode": "all"}),
        "options": HubOptions(),
        "now": NOW,
        "intervals": {ISSUE_CACHE: MINUTE, CPU_SOURCE: SECONDS_3},
    }
    values.update(overrides)
    return PublishInputs(**values)


def _real_registries() -> Registries:
    return Registries(
        selectors=rows.ROW_SELECTORS,
        contributors=assess.CONTRIBUTORS,
        view_modes=VIEW_MODES,
        link_builders=links.LINK_INDEX_BUILDERS,
        grouper=groups.GROUPER,
        segments=footer.SEGMENTS,
        columns=COLUMNS,
    )


def _cpu_segment() -> FooterSegment:
    def render(snapshot: Any) -> FooterItem | None:
        fact = snapshot.global_facts.get(CPU)
        return FooterItem(f"cpu {fact.value}") if fact is not None else None

    return FooterSegment("cpu", 1, render)


def _registries() -> Registries:
    return Registries(
        selectors=[select_all()],
        contributors=[],
        view_modes=VIEW_MODES,
        link_builders=[],
        grouper=FlatGrouper(),
        segments=[_cpu_segment()],
    )


def _cpu(value: float, at: Any = NOW, error: str | None = None) -> Any:
    return {CPU_SOURCE: {CPU: Fact(value, at, error)}}


# --- guard: no row reads a footer-only fact ------------------------------------


def test_cpu_value_changes_no_row_or_group() -> None:
    globals_ = {ISSUE_CACHE: {ME: Fact("me", NOW)}}
    low = _inputs(_view(global_facts={**globals_, **_cpu(5.0)}))
    high = _inputs(_view(global_facts={**globals_, **_cpu(95.0)}))
    a, _ = build_snapshot(low, _real_registries())
    b, _ = build_snapshot(high, _real_registries())
    assert a.scope_rows
    assert a.scope_rows == b.scope_rows
    assert a.rows == b.rows
    assert a.groups == b.groups
    assert [r.render for r in a.scope_rows] == [r.render for r in b.scope_rows]


# --- next_stale_at ------------------------------------------------------------


def test_next_stale_at_returns_the_earliest_future_deadline() -> None:
    facts = [("a", Fact(1, NOW)), ("b", Fact(1, NOW - MINUTE))]
    intervals = {"a": MINUTE, "b": MINUTE}
    assert next_stale_at(facts, intervals, NOW) == NOW + 2 * MINUTE


def test_next_stale_at_skips_unqualified_facts() -> None:
    facts = [
        ("err", Fact(1, NOW, "boom")),
        ("unread", Fact(1, None)),
        ("paused", Fact(1, NOW)),
        ("unknown", Fact(1, NOW)),
        ("stale", Fact(1, NOW - 3 * MINUTE)),
        ("ok", Fact(1, NOW - MINUTE)),
    ]
    intervals = {
        "err": timedelta(seconds=1),
        "unread": timedelta(seconds=1),
        "paused": None,
        "stale": MINUTE,
        "ok": 2 * MINUTE,
    }
    assert next_stale_at(facts, intervals, NOW) == NOW + 5 * MINUTE


def test_next_stale_at_is_none_when_nothing_qualifies() -> None:
    assert next_stale_at([], {}, NOW) is None
    assert next_stale_at([("a", Fact(1, NOW - 3 * MINUTE))], {"a": MINUTE}, NOW) is None


# --- full_build ---------------------------------------------------------------


def test_full_build_deadline_from_issue_row_and_global_facts() -> None:
    state = _view(
        issues=_issues(1, at=NOW - MINUTE),
        row_facts={"part": {("owner/repo", 1): Fact(1, NOW)}},
        global_facts={"glob": {G1: Fact(1, NOW)}},
    )
    intervals = {ISSUE_CACHE: MINUTE, "part": 10 * MINUTE, "glob": 5 * MINUTE}
    build = full_build(_inputs(state, intervals=intervals))
    assert build == FullBuild(
        at=NOW, deadline=NOW + 2 * MINUTE, stale_globals=frozenset(), paused=False
    )
    later = full_build(
        _inputs(state, intervals={**intervals, ISSUE_CACHE: 100 * MINUTE})
    )
    assert later.deadline == NOW + 15 * MINUTE


def test_full_build_without_deadline_while_paused() -> None:
    state = _view(global_facts=_cpu(1.0, error="boom"))
    build = full_build(_inputs(state, paused_until=NOW + MINUTE))
    assert build.deadline is None
    assert build.paused is True
    assert build.stale_globals == frozenset()


def test_full_build_ignores_hidden_repo_issues() -> None:
    registry = make_registry("repo", "hidden")
    state = _view(
        issues={
            **_issues(1, at=NOW - 2 * MINUTE + timedelta(seconds=1)),
            **_issues(1, repo="owner/hidden", at=NOW - 2 * MINUTE),
        },
    )
    settings = Settings({"repos": {"hidden": {"show": False}}})
    build = full_build(
        _inputs(
            state, registry=registry, settings=settings, intervals={ISSUE_CACHE: MINUTE}
        )
    )
    assert build.deadline == NOW + MINUTE + timedelta(seconds=1)


def test_full_build_ignores_cpu_global_fact() -> None:
    state = _view(issues={}, global_facts=_cpu(1.0))
    assert full_build(_inputs(state)).deadline is None


# --- rows_reusable ------------------------------------------------------------


def _last(**overrides: Any) -> FullBuild:
    values: dict[str, Any] = {
        "at": NOW,
        "deadline": NOW + MINUTE,
        "stale_globals": frozenset(),
        "paused": False,
    }
    values.update(overrides)
    return FullBuild(**values)


def _at(seconds: float, **overrides: Any) -> PublishInputs:
    state = _view(global_facts=_cpu(1.0, at=NOW + timedelta(seconds=seconds)))
    return _inputs(state, now=NOW + timedelta(seconds=seconds), **overrides)


def test_rows_reusable_before_deadline_and_floor() -> None:
    assert rows_reusable(_last(), _at(10)) is True
    assert rows_reusable(_last(deadline=None), _at(29)) is True


def test_rows_not_reusable_at_or_after_the_deadline() -> None:
    last = _last(deadline=NOW + timedelta(seconds=10))
    assert rows_reusable(last, _at(10)) is False
    assert rows_reusable(last, _at(11)) is False


def test_rows_not_reusable_at_the_floor() -> None:
    floor = FULL_BUILD_FLOOR.total_seconds()
    assert rows_reusable(_last(deadline=None), _at(floor)) is False


def test_rows_not_reusable_on_a_pause_change() -> None:
    assert rows_reusable(_last(), _at(1, paused_until=NOW + MINUTE)) is False
    assert rows_reusable(_last(paused=True), _at(1)) is False


def test_rows_not_reusable_on_changed_stale_globals() -> None:
    state = _view(global_facts=_cpu(1.0, error="boom"))
    assert rows_reusable(_last(), _inputs(state)) is False
    assert rows_reusable(_last(stale_globals=frozenset({"cpu"})), _at(1)) is False


# --- footer_snapshot ----------------------------------------------------------


def test_footer_snapshot_keeps_rows_and_refreshes_the_envelope() -> None:
    registries = _registries()
    prev, _ = build_snapshot(_inputs(_view(global_facts=_cpu(1.0))), registries)
    later = NOW + SECONDS_3
    sources = {CPU_SOURCE: SourceState(last_ok=later)}
    state = _view(global_facts=_cpu(42.0, at=later), sources=sources)
    registry = RepoRegistry(refs=REGISTRY.refs, errors={RepoName("broken"): "bad"})
    inputs = _inputs(state, now=later, registry=registry)
    result = footer_snapshot(prev, inputs, registries)
    assert result.groups is prev.groups
    assert result.rows is prev.rows
    assert result.scope_rows is prev.scope_rows
    assert result.issues is prev.issues
    assert result.global_facts[STATUS_ROWS] is prev.global_facts[STATUS_ROWS]
    assert result.global_facts[CPU] == Fact(42.0, later)
    assert [item.text for item in result.footer] == ["cpu 42.0"]
    assert result.taken_at == later
    assert result.sources == sources
    assert "broken" in result.repos
    full, _ = build_snapshot(inputs, registries)
    for f in dataclasses.fields(full):
        if f.name not in {"global_facts"}:
            assert getattr(result, f.name) == getattr(full, f.name), f.name


def test_footer_items_carry_the_segment_action() -> None:
    def render(_snapshot: Any) -> FooterItem:
        return FooterItem("click me", action="ignored")

    registries = dataclasses.replace(
        _registries(),
        segments=[
            FooterSegment("clicky", 1, render, zone="right", action="open_dialog"),
            FooterSegment("plain", 2, lambda _s: FooterItem("plain")),
        ],
    )
    built, _ = build_snapshot(_inputs(_view()), registries)
    refreshed = footer_snapshot(built, _inputs(_view()), registries)
    for snapshot in (built, refreshed):
        by_id = {item.id: item for item in snapshot.footer}
        assert by_id["clicky"].action == "open_dialog"
        assert by_id["clicky"].zone == "right"
        assert by_id["plain"].action is None


def test_settings_problem_reaches_snapshot_and_footer() -> None:
    problem = SettingsLoadProblem("defaults", Path("hub.json"), "Expecting value", None)
    registries = _real_registries()
    inputs = _inputs(_view(), settings_problem=problem)
    prev, _ = build_snapshot(inputs, registries)
    assert prev.settings_problem is problem
    assert "settings_notice" in [item.id for item in prev.footer]
    later = _inputs(_view(), settings_problem=problem, now=NOW + SECONDS_3)
    result = footer_snapshot(prev, later, registries)
    assert result.settings_problem is problem
    assert "settings_notice" in [item.id for item in result.footer]
