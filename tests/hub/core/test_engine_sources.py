"""Tests for hub.core.engine: sources, refresh, publishes and settings changes."""

from __future__ import annotations

import dataclasses
import logging
import time
from datetime import timedelta
from typing import Any

import pytest

from mcp_coder.hub.core.assess.base import RowDraft
from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.filters import Filters
from mcp_coder.hub.core.footer.base import FooterSegment
from mcp_coder.hub.core.model import (
    AssessContext,
    CellKey,
    Fact,
    FooterItem,
    HubSnapshot,
    IssueKey,
    LinkIndex,
    PartKey,
    RepoName,
    RowFacts,
)
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.results import RefreshOutcome, SourceResult
from mcp_coder.hub.core.rows.base import RowSelector
from tests.hub.builders import (
    NOW,
    PART_CELL,
    FnContributor,
    issue_facts,
    make_issue,
    make_registry,
    part_cell,
    select_all,
)
from tests.hub.conftest import (
    EngineFactory,
    FakeClock,
    FakeSource,
    SnapshotRecorder,
    wait_for,
)

K1 = ("owner/repo", 1)
K2 = ("owner/repo", 2)
K3 = ("owner/repo", 3)
COUNT: PartKey[int] = PartKey("count")
VALUE: CellKey[Any] = CellKey("value")
DONE = RefreshOutcome.DONE
ERROR = RefreshOutcome.ERROR


def _finished(name: str) -> Any:
    def check(snapshot: HubSnapshot) -> bool:
        state = snapshot.sources.get(name)
        return (
            state is not None and not state.running and state.last_started is not None
        )

    return check


def _start(
    factory: EngineFactory, *sources: FakeSource, **overrides: Any
) -> tuple[HubEngine, SnapshotRecorder, FakeClock]:
    """Start an engine and wait until the start-up publishes are done."""
    recorder = SnapshotRecorder()
    clock = FakeClock()
    engine = factory(
        sources=list(sources), on_snapshot=recorder, clock=clock, **overrides
    )
    engine.start()
    for source in sources:
        if source.gate.is_set():
            recorder.wait(_finished(source.name))
    engine.set_view_mode(engine.snapshot.view_mode.id).result(5)
    return engine, recorder, clock


def _cells(snapshot: HubSnapshot, key: CellKey[Any] = PART_CELL) -> dict[Any, Any]:
    return {row.key: row.cells.get(key) for row in snapshot.scope_rows}


def test_second_run_replaces_row_facts(engine_factory: EngineFactory) -> None:
    src = FakeSource(
        result=SourceResult(
            issues=issue_facts(1, 2), facts={K1: Fact("a", NOW), K2: Fact("b", NOW)}
        )
    )
    engine, _, _ = _start(engine_factory, src, contributors=[part_cell("src")])
    assert _cells(engine.snapshot) == {K1: ("a", None), K2: ("b", None)}
    src.result = SourceResult(issues=issue_facts(1, 2), facts={K2: Fact("c", NOW)})
    assert engine.refresh("src").result(5) is DONE
    assert _cells(engine.snapshot) == {K1: None, K2: ("c", None)}


def test_failing_run_keeps_values_and_publishes_error(
    engine_factory: EngineFactory,
) -> None:
    src = FakeSource(
        result=SourceResult(
            issues=issue_facts(1),
            facts={K1: Fact("a", NOW)},
            global_facts={COUNT: Fact(1, NOW)},
        )
    )
    engine, recorder, _ = _start(engine_factory, src, contributors=[part_cell("src")])
    src.result = RuntimeError("boom")
    assert engine.refresh("src").result(5) is ERROR
    snapshot = engine.snapshot
    assert recorder.last is snapshot
    assert _cells(snapshot) == {K1: ("a", "boom")}
    assert snapshot.global_facts[COUNT] == Fact(1, NOW, "boom")
    assert snapshot.sources["src"].last_error == "boom"
    src.result = SourceResult(issues=issue_facts(1), facts={K1: Fact("b", NOW)})
    assert engine.refresh("src").result(5) is DONE
    assert _cells(engine.snapshot) == {K1: ("b", None)}
    assert engine.snapshot.sources["src"].last_error is None


def test_failing_issue_cache_marks_its_issue_facts(
    engine_factory: EngineFactory,
) -> None:
    def issue_error(facts: RowFacts, _c: AssessContext, draft: RowDraft) -> None:
        draft.set_cell(VALUE, facts.issue.error)

    src = FakeSource(
        "issue_cache",
        result=SourceResult(
            issues=issue_facts(1), repo_fetched={RepoName("repo"): NOW}
        ),
    )
    engine, _, _ = _start(
        engine_factory, src, contributors=[FnContributor("err", 1, issue_error)]
    )
    src.result = RuntimeError("network down")
    assert engine.refresh("issue_cache").result(5) is ERROR
    assert set(engine.snapshot.issues) == {K1}
    assert _cells(engine.snapshot, VALUE) == {K1: "network down"}


def test_last_started_set_when_the_run_starts(engine_factory: EngineFactory) -> None:
    src = FakeSource()
    src.gate.clear()
    try:
        engine, _, clock = _start(engine_factory, src)
        wait_for(lambda: src.polls == 1)
        engine.set_filters(Filters()).result(5)
        state = engine.snapshot.sources["src"]
        assert state.running is True
        assert state.last_started == clock()
        assert state.last_ok is None
    finally:
        src.gate.set()


def test_after_trigger_while_running_queues_one_rerun(
    engine_factory: EngineFactory,
) -> None:
    lead = FakeSource("lead")
    follow = FakeSource("follow", after=("lead",))
    follow.gate.clear()
    try:
        _, recorder, _ = _start(engine_factory, lead, follow)
        wait_for(lambda: follow.polls == 1)
        recorder.wait(_finished("lead"))
        follow.gate.set()
        wait_for(lambda: follow.polls == 2)
        recorder.wait(_finished("follow"))
        time.sleep(0.2)
        assert follow.polls == 2
    finally:
        follow.gate.set()


def test_refresh_outcomes(engine_factory: EngineFactory) -> None:
    src = FakeSource()
    engine, _, _ = _start(engine_factory, src)
    assert engine.refresh("src").result(5) is DONE
    assert engine.refresh().result(5) is DONE
    assert engine.refresh("unknown").result(5) is ERROR
    src.result = RuntimeError("boom")
    assert engine.refresh("src").result(5) is ERROR
    assert engine.refresh().result(5) is ERROR


def test_refresh_full_reaches_poll_context(engine_factory: EngineFactory) -> None:
    src = FakeSource()
    engine, _, _ = _start(engine_factory, src)
    engine.refresh("src", full=True).result(5)
    assert src.contexts[-1].full is True
    engine.refresh("src").result(5)
    assert src.contexts[-1].full is False


def test_refresh_all_full_reaches_every_enabled_source(
    engine_factory: EngineFactory,
) -> None:
    first = FakeSource("first")
    second = FakeSource("second")
    engine, _, _ = _start(engine_factory, first, second)
    assert engine.refresh(None, full=True).result(5) is DONE
    assert first.contexts[-1].full is True
    assert second.contexts[-1].full is True


def test_full_refresh_while_running_reaches_queued_rerun_only(
    engine_factory: EngineFactory,
) -> None:
    src = FakeSource()
    src.gate.clear()
    try:
        engine, _, clock = _start(engine_factory, src)
        wait_for(lambda: src.polls == 1)
        future = engine.refresh("src", full=True)
        src.gate.set()
        assert future.result(5) is DONE
        assert [ctx.full for ctx in src.contexts] == [False, True]
        clock.advance(src.interval)
        engine.tick()
        wait_for(lambda: src.polls == 3)
        assert src.contexts[2].full is False
    finally:
        src.gate.set()


def _mark(engine: HubEngine, *keys: IssueKey) -> None:
    engine._source_runner.add_forced({"src": frozenset(keys)})


def test_force_marks_are_taken_by_the_next_run(engine_factory: EngineFactory) -> None:
    src = FakeSource()
    engine, _, _ = _start(engine_factory, src)
    _mark(engine, K1)
    assert engine.refresh("src").result(5) is DONE
    assert src.contexts[-1].forced == {K1}
    assert engine.refresh("src").result(5) is DONE
    assert src.contexts[-1].forced == frozenset()


def test_force_marks_are_put_back_when_the_poll_raises(
    engine_factory: EngineFactory,
) -> None:
    src = FakeSource()
    engine, _, _ = _start(engine_factory, src)
    _mark(engine, K1)
    src.result = RuntimeError("boom")
    assert engine.refresh("src").result(5) is ERROR
    assert src.contexts[-1].forced == {K1}
    src.result = SourceResult()
    assert engine.refresh("src").result(5) is DONE
    assert src.contexts[-1].forced == {K1}


def test_force_marks_are_put_back_when_the_merge_fails(
    engine_factory: EngineFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("merge bug")

    src = FakeSource()
    engine, _, _ = _start(engine_factory, src)
    _mark(engine, K1)
    with monkeypatch.context() as patch:
        patch.setattr(engine._state, "merge", fail)
        assert engine.refresh("src").result(5) is ERROR
    assert src.contexts[-1].forced == {K1}
    assert engine.refresh("src").result(5) is DONE
    assert src.contexts[-1].forced == {K1}


def _run_with_queued_rerun(
    engine: HubEngine, src: FakeSource, during: IssueKey
) -> tuple[frozenset[IssueKey], frozenset[IssueKey]]:
    """Run ``src`` with K1 marked, mark ``during`` while it runs, queue a re-run.

    Returns:
        The forced keys of the run and of the queued re-run.
    """
    polls = src.polls
    src.gate.clear()
    try:
        _mark(engine, K1)
        first = engine.refresh("src")
        wait_for(lambda: src.polls == polls + 1)
        _mark(engine, during)
        second = engine.refresh("src")
        src.gate.set()
        first.result(5)
        second.result(5)
    finally:
        src.gate.set()
    return src.contexts[polls].forced, src.contexts[polls + 1].forced


def test_queued_rerun_takes_put_back_and_new_marks(
    engine_factory: EngineFactory,
) -> None:
    src = FakeSource()
    engine, _, _ = _start(engine_factory, src)
    src.result = RuntimeError("boom")
    assert _run_with_queued_rerun(engine, src, K2) == (
        frozenset({K1}),
        frozenset({K1, K2}),
    )


def test_mark_set_during_a_done_run_reaches_the_queued_rerun(
    engine_factory: EngineFactory,
) -> None:
    src = FakeSource()
    engine, _, _ = _start(engine_factory, src)
    assert _run_with_queued_rerun(engine, src, K1) == (
        frozenset({K1}),
        frozenset({K1}),
    )


def test_every_on_snapshot_call_runs_on_the_publish_worker(
    engine_factory: EngineFactory,
) -> None:
    src = FakeSource(result=SourceResult(issues=issue_facts(1)))
    engine, recorder, _ = _start(engine_factory, src)
    engine.refresh("src").result(5)
    engine.set_view_mode("all").result(5)
    assert len(recorder.threads) >= 3
    assert all(name.startswith("hub-publish-") for name in recorder.threads)


def test_set_filters_and_view_mode_republish_without_poll(
    engine_factory: EngineFactory,
) -> None:
    def bot(_f: RowFacts, _c: AssessContext, draft: RowDraft) -> None:
        draft.category = "bot_pickup"

    src = FakeSource(result=SourceResult(issues=issue_facts(1)))
    engine, recorder, _ = _start(
        engine_factory, src, contributors=[FnContributor("bot", 1, bot)]
    )
    polls = src.polls
    assert len(engine.snapshot.rows) == 1
    assert engine.set_filters(Filters(show_bot=False)).result(5) is None
    assert not engine.snapshot.rows
    assert len(engine.snapshot.scope_rows) == 1
    assert engine.settings.get("filters.show_bot") is False
    assert engine.set_view_mode("all").result(5) is None
    assert engine.snapshot.view_mode.id == "all"
    assert engine.settings.get("view_mode") == "all"
    assert recorder.last is engine.snapshot
    assert src.polls == polls


def test_show_setting_hides_rows_and_show_on_refreshes_issue_cache(
    engine_factory: EngineFactory,
) -> None:
    src = FakeSource("issue_cache", result=SourceResult(issues=issue_facts(1)))
    engine, recorder, _ = _start(engine_factory, src)
    polls = src.polls
    assert len(engine.snapshot.rows) == 1
    engine.settings.update("repos.repo.show", lambda _old: False)
    recorder.wait(lambda s: not s.rows and not s.issues)
    assert src.polls == polls
    engine.settings.update("repos.repo.show", lambda _old: True)
    wait_for(lambda: src.polls == polls + 1)
    recorder.wait(lambda s: len(s.rows) == 1)


def test_assess_context_settings_are_a_snapshot(engine_factory: EngineFactory) -> None:
    seen: list[AssessContext] = []

    def record(_f: RowFacts, ctx: AssessContext, _d: RowDraft) -> None:
        seen.append(ctx)

    src = FakeSource(result=SourceResult(issues=issue_facts(1)))
    engine, _, _ = _start(
        engine_factory, src, contributors=[FnContributor("rec", 1, record)]
    )
    old = seen[-1]
    engine.settings.update("custom.flag", lambda _old: True)
    wait_for(lambda: seen[-1].settings.get("custom.flag") is True)
    assert old.settings.get("custom.flag") is None


def test_contributor_reads_a_global_fact(engine_factory: EngineFactory) -> None:
    def read(_f: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        fact = ctx.global_facts.get(COUNT)
        draft.set_cell(VALUE, fact.value if fact is not None else None)

    src = FakeSource(
        result=SourceResult(issues=issue_facts(1), global_facts={COUNT: Fact(3, NOW)})
    )
    engine, _, _ = _start(
        engine_factory, src, contributors=[FnContributor("read", 1, read)]
    )
    assert _cells(engine.snapshot, VALUE) == {K1: 3}


def test_registered_selector_link_builder_and_segment_appear(
    engine_factory: EngineFactory,
) -> None:
    def builder(links: LinkIndex, issues: Any, *_: Any) -> LinkIndex:
        return dataclasses.replace(links, next_to_pick=frozenset(issues))

    segment = FooterSegment("count", 1, lambda s: FooterItem(f"{len(s.rows)} rows"))
    src = FakeSource(result=SourceResult(issues=issue_facts(1)))
    engine, _, _ = _start(
        engine_factory,
        src,
        selectors=[select_all(), select_all("picker", 20)],
        link_builders=[builder],
        segments=[segment],
    )
    snapshot = engine.snapshot
    assert snapshot.rows[0].selected_by == ("active", "picker")
    assert snapshot.rows[0].next_to_pick is True
    assert snapshot.links.next_to_pick == {K1}
    assert [item.text for item in snapshot.footer] == ["1 rows"]


def test_active_keys_are_the_active_selector_picks(
    engine_factory: EngineFactory,
) -> None:
    active = RowSelector(
        "active",
        10,
        frozenset({"active", "all"}),
        lambda issues, *_: {key for key in issues if key[1] == 1},
    )
    all_open = RowSelector(
        "all_open", 20, frozenset({"all"}), lambda issues, *_: set(issues)
    )
    src = FakeSource(result=SourceResult(issues=issue_facts(1, 2)))
    engine, _, _ = _start(engine_factory, src, selectors=[active, all_open])
    engine.set_view_mode("all").result(5)
    assert {row.key for row in engine.snapshot.scope_rows} == {K1, K2}
    engine.refresh("src").result(5)
    assert src.contexts[-1].active_keys == {K1}


def test_publish_marks_open_active_rows_as_seen_active(
    engine_factory: EngineFactory,
) -> None:
    def labelled(issues: Any, *_: Any) -> set[Any]:
        return {key for key, issue in issues.items() if issue["labels"]}

    active = RowSelector("active", 10, frozenset({"active", "all"}), labelled)
    other = RowSelector(
        "other", 20, frozenset({"active", "all"}), lambda issues, *_: set(issues)
    )
    status = ["status-04:plan-review"]
    src = FakeSource(
        result=SourceResult(
            issues={
                K1: Fact(make_issue(1, labels=status), NOW),
                K2: Fact(make_issue(2, labels=status, state="closed"), NOW),
                K3: Fact(make_issue(3), NOW),
            }
        )
    )
    seen: list[AssessContext] = []

    def record(_f: RowFacts, ctx: AssessContext, _d: RowDraft) -> None:
        seen.append(ctx)

    engine, _, _ = _start(
        engine_factory,
        src,
        selectors=[active, other],
        contributors=[FnContributor("rec", 1, record)],
    )
    assert {row.key for row in engine.snapshot.scope_rows} == {K1, K2, K3}
    engine.set_filters(Filters()).result(5)
    memory = seen[-1].memory
    assert memory[K1].seen_active_open is True
    assert K2 not in memory or memory[K2].seen_active_open is False
    assert K3 not in memory or memory[K3].seen_active_open is False


def test_raising_contributor_keeps_snapshot_and_resets_the_source(
    engine_factory: EngineFactory, caplog: pytest.LogCaptureFixture
) -> None:
    fail = [False]

    def maybe_fail(_f: RowFacts, _c: AssessContext, _d: RowDraft) -> None:
        if fail[0]:
            raise RuntimeError("contributor bug")

    src = FakeSource(result=SourceResult(issues=issue_facts(1)))
    engine, _, clock = _start(
        engine_factory, src, contributors=[FnContributor("bug", 1, maybe_fail)]
    )
    previous = engine.snapshot
    polls = src.polls
    fail[0] = True
    with caplog.at_level(logging.ERROR, logger="mcp_coder.hub.core.engine_publish"):
        assert engine.refresh("src").result(5) is DONE
    assert engine.snapshot is previous
    assert "Hub publish failed" in caplog.text
    fail[0] = False
    clock.advance(src.interval)
    engine.tick()
    wait_for(lambda: src.polls == polls + 2)


def test_registry_error_in_loop_thread_keeps_the_loop_alive(
    engine_factory: EngineFactory, caplog: pytest.LogCaptureFixture
) -> None:
    calls = [0]

    def registry() -> tuple[RepoRegistry, str | None]:
        calls[0] += 1
        if calls[0] == 2:
            raise OSError("config.toml locked")
        return make_registry("repo"), None

    # interval 0 with a fixed clock: due on every tick the source is idle
    src = FakeSource(interval=timedelta(0))
    with caplog.at_level(logging.ERROR, logger="mcp_coder.hub.core.engine"):
        engine = engine_factory(sources=[src], registry=registry, tick_seconds=0.02)
        engine.start()
        wait_for(lambda: src.polls >= 2)
        engine.stop()
    assert calls[0] >= 3
    assert "Hub scheduler tick failed" in caplog.text
