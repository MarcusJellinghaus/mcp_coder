"""Tests for hub.core.engine: ``run_action``."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any

import pytest

from mcp_coder.hub.core.actions.base import Action, ActionContext, ActionScope
from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.model import HubSnapshot, IssueKey, RepoName, RowView
from mcp_coder.hub.core.results import ActionResult, SourceResult
from mcp_coder.mcp_workspace_github import GitHubRateLimitError
from tests.hub.builders import issue_facts
from tests.hub.conftest import EngineFactory, FakeSource, SnapshotRecorder, wait_for

K1 = ("owner/repo", 1)
K2 = ("owner/repo", 2)
STOP_TIMEOUT = 0.5
MARGIN = 0.5

RunFn = Callable[[ActionContext, RowView | None], ActionResult]


def _action(
    action_id: str,
    run: RunFn,
    scope: ActionScope = "row",
    *,
    long_running: bool = False,
    busy_label: str | None = None,
) -> Action:
    return Action(
        id=action_id,
        label=action_id,
        order=1,
        scope=scope,
        applies=lambda *_: True,
        run=run,
        long_running=long_running,
        busy_label=busy_label,
    )


class Blocking:
    """Action run that records its thread name and waits for ``release``."""

    def __init__(self) -> None:
        self.release = threading.Event()
        self.threads: list[str] = []
        self._lock = threading.Lock()

    def __call__(self, ctx: ActionContext, row: RowView | None) -> ActionResult:
        """Record the thread, wait, succeed."""
        del ctx, row
        with self._lock:
            self.threads.append(threading.current_thread().name)
        self.release.wait(10)
        return ActionResult(ok=True)

    @property
    def runs(self) -> int:
        """Number of runs started."""
        with self._lock:
            return len(self.threads)


@pytest.fixture(name="blocking")
def fixture_blocking() -> Iterator[Blocking]:
    """A ``Blocking`` run, released at teardown."""
    block = Blocking()
    yield block
    block.release.set()


def _busy(snapshot: HubSnapshot, key: IssueKey) -> str | None:
    return next(row.busy for row in snapshot.scope_rows if row.key == key)


def _start(
    factory: EngineFactory,
    actions: list[Action],
    recorder: SnapshotRecorder | None = None,
    **overrides: Any,
) -> tuple[HubEngine, FakeSource]:
    """Start an engine with one source of issues 1 and 2; wait for its rows."""
    recorder = recorder if recorder is not None else SnapshotRecorder()
    src = FakeSource(result=SourceResult(issues=issue_facts(1, 2)))
    engine = factory(sources=[src], actions=actions, on_snapshot=recorder, **overrides)
    engine.start()

    def ready(snapshot: HubSnapshot) -> bool:
        state = snapshot.sources.get("src")
        return len(snapshot.rows) == 2 and state is not None and not state.running

    recorder.wait(ready)
    engine.set_view_mode(engine.snapshot.view_mode.id).result(5)
    return engine, src


def test_payload_reaches_the_future_unchanged(engine_factory: EngineFactory) -> None:
    payload = object()
    action = _action("hist", lambda _c, _r: ActionResult(ok=True, payload=payload))
    engine, _ = _start(engine_factory, [action])
    result = engine.run_action("hist", key=K1).result(5)
    assert result.ok is True
    assert result.payload is payload


def test_action_gets_row_and_context(engine_factory: EngineFactory) -> None:
    seen: list[tuple[ActionContext, RowView | None]] = []

    def run(ctx: ActionContext, row: RowView | None) -> ActionResult:
        seen.append((ctx, row))
        return ActionResult(ok=True)

    engine, _ = _start(
        engine_factory, [_action("look", run), _action("glance", run, "global")]
    )
    engine.run_action("look", key=K2, repo=RepoName("repo")).result(5)
    engine.run_action("glance").result(5)
    assert len(seen) == 2
    ctx, row = seen[0]
    no_row = seen[1][1]
    assert row is not None and row.key == K2
    assert ctx.repo == "repo"
    assert ctx.registry.by_name("repo") is not None
    assert no_row is None


def test_removed_issues_remove_the_row(engine_factory: EngineFactory) -> None:
    action = _action(
        "gone", lambda _c, _r: ActionResult(ok=True, removed_issues=frozenset({K1}))
    )
    engine, _ = _start(engine_factory, [action])
    engine.run_action("gone", key=K1).result(5)
    assert [row.key for row in engine.snapshot.rows] == [K2]
    assert set(engine.snapshot.issues) == {K2}


def test_refresh_request_polls_the_source_full(engine_factory: EngineFactory) -> None:
    action = _action(
        "full", lambda _c, _r: ActionResult(ok=True, refresh={"src": True}), "global"
    )
    engine, src = _start(engine_factory, [action])
    polls = src.polls
    engine.run_action("full").result(5)
    wait_for(lambda: src.polls == polls + 1)
    assert src.contexts[-1].full is True


def _force_action(force: dict[str, frozenset[IssueKey]] | None = None) -> Action:
    """A global action marking K1 for ``src`` (or ``force``) and refreshing ``src``."""
    marks = force if force is not None else {"src": frozenset({K1})}
    return _action(
        "force",
        lambda _c, _r: ActionResult(ok=True, force=marks, refresh={"src": False}),
        "global",
    )


def _raise(*_args: Any, **_kwargs: Any) -> None:
    raise RuntimeError("merge bug")


def test_force_marks_reach_the_requested_poll(engine_factory: EngineFactory) -> None:
    engine, src = _start(engine_factory, [_force_action()])
    polls = src.polls
    assert engine.run_action("force").result(5).ok is True
    wait_for(lambda: src.polls == polls + 1)
    assert src.contexts[-1].forced == {K1}


@pytest.mark.parametrize("step", ["_merge", "_publish"])
def test_no_force_marks_when_merge_or_publish_fails(
    engine_factory: EngineFactory, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    engine, src = _start(engine_factory, [_force_action()])
    monkeypatch.setattr(engine._action_runner, step, _raise)
    polls = src.polls
    engine.run_action("force").result(5)
    wait_for(lambda: src.polls == polls + 1)
    assert src.contexts[-1].forced == frozenset()
    engine.refresh("src").result(5)
    assert src.contexts[-1].forced == frozenset()


def test_force_marks_for_an_unknown_source_are_ignored(
    engine_factory: EngineFactory,
) -> None:
    action = _force_action({"nope": frozenset({K1})})
    engine, src = _start(engine_factory, [action])
    polls = src.polls
    assert engine.run_action("force").result(5).ok is True
    wait_for(lambda: src.polls == polls + 1)
    assert src.contexts[-1].forced == frozenset()


def test_raising_action_resolves_not_ok(engine_factory: EngineFactory) -> None:
    def fail(_c: ActionContext, _r: RowView | None) -> ActionResult:
        raise RuntimeError("no network")

    engine, _ = _start(engine_factory, [_action("fail", fail)])
    result = engine.run_action("fail", key=K1).result(5)
    assert result.ok is False
    assert result.message == "no network"


def test_row_action_without_a_row_is_rejected(engine_factory: EngineFactory) -> None:
    runs: list[RowView | None] = []

    def run(_c: ActionContext, row: RowView | None) -> ActionResult:
        runs.append(row)
        return ActionResult(ok=True)

    engine, _ = _start(engine_factory, [_action("look", run)])
    result = engine.run_action("look").result(5)
    assert result.ok is False
    assert not runs


def test_unknown_action_resolves_not_ok(engine_factory: EngineFactory) -> None:
    engine, _ = _start(engine_factory, [])
    result = engine.run_action("nope").result(5)
    assert result.ok is False
    assert "nope" in result.message


def test_long_running_action_runs_on_the_long_running_pool(
    engine_factory: EngineFactory,
) -> None:
    names: list[str] = []

    def run(_c: ActionContext, _r: RowView | None) -> ActionResult:
        names.append(threading.current_thread().name)
        return ActionResult(ok=True)

    actions = [
        _action("long", run, "global", long_running=True),
        _action("short", run, "global"),
    ]
    engine, _ = _start(engine_factory, actions)
    assert engine.run_action("long").result(5).ok is True
    assert engine.run_action("short").result(5).ok is True
    assert names[0].startswith("hub-action-long-")
    assert names[1].startswith("hub-action-")
    assert not names[1].startswith("hub-action-long-")


def test_blocked_long_running_actions_do_not_block_normal_actions(
    engine_factory: EngineFactory, blocking: Blocking
) -> None:
    actions = [
        _action("long", blocking, "global", long_running=True),
        _action("short", lambda _c, _r: ActionResult(ok=True), "global"),
    ]
    engine, _ = _start(engine_factory, actions)
    first = engine.run_action("long")
    second = engine.run_action("long")
    wait_for(lambda: blocking.runs == 2)
    assert engine.run_action("short").result(5).ok is True
    assert not first.done() and not second.done()
    blocking.release.set()
    assert first.result(5).ok is True
    assert second.result(5).ok is True


def test_at_most_two_long_running_actions_run_at_once(
    engine_factory: EngineFactory,
) -> None:
    gates = [threading.Event() for _ in range(3)]
    started = [threading.Event() for _ in range(3)]

    def make(index: int) -> RunFn:
        def run(_c: ActionContext, _r: RowView | None) -> ActionResult:
            started[index].set()
            gates[index].wait(10)
            return ActionResult(ok=True)

        return run

    actions = [
        _action(f"long{i}", make(i), "global", long_running=True) for i in range(3)
    ]
    try:
        engine, _ = _start(engine_factory, actions)
        futures = [engine.run_action(f"long{i}") for i in range(3)]
        assert started[0].wait(5)
        assert started[1].wait(5)
        assert not started[2].wait(0.2)
        gates[0].set()
        assert futures[0].result(5).ok is True
        assert started[2].wait(5)
        gates[1].set()
        gates[2].set()
        assert futures[1].result(5).ok is True
        assert futures[2].result(5).ok is True
    finally:
        for gate in gates:
            gate.set()


def test_long_running_row_action_holds_the_row_slot(
    engine_factory: EngineFactory, blocking: Blocking
) -> None:
    recorder = SnapshotRecorder()
    actions = [
        _action("long", blocking, long_running=True, busy_label="opening"),
        _action("short", lambda _c, _r: ActionResult(ok=True)),
    ]
    engine, _ = _start(engine_factory, actions, recorder=recorder)
    future = engine.run_action("long", key=K1)
    wait_for(lambda: blocking.runs == 1)
    recorder.wait(lambda s: _busy(s, K1) == "opening")
    for action_id in ("long", "short"):
        rejected = engine.run_action(action_id, key=K1).result(1)
        assert rejected.ok is False
        assert rejected.message == "row is busy"
    assert engine.run_action("short", key=K2).result(5).ok is True
    blocking.release.set()
    assert future.result(5).ok is True
    assert _busy(engine.snapshot, K1) is None


def test_stop_is_bounded_while_a_long_running_action_hangs(
    engine_factory: EngineFactory, blocking: Blocking
) -> None:
    action = _action("long", blocking, "global", long_running=True)
    engine, _ = _start(engine_factory, [action], stop_timeout=STOP_TIMEOUT)
    engine.run_action("long")
    wait_for(lambda: blocking.runs == 1)
    started = time.monotonic()
    engine.stop()
    assert time.monotonic() - started < STOP_TIMEOUT + MARGIN


def test_long_running_rate_limit_names_the_reset_and_never_pauses(
    engine_factory: EngineFactory,
) -> None:
    def run(_c: ActionContext, _r: RowView | None) -> ActionResult:
        raise GitHubRateLimitError(
            "limit", reset_at=datetime(2026, 1, 1, 12, 34, tzinfo=UTC)
        )

    engine, _ = _start(
        engine_factory, [_action("rl", run, "global", long_running=True)]
    )
    result = engine.run_action("rl").result(5)
    assert result.ok is False
    assert "12:34 UTC" in result.message
    assert engine.snapshot.paused_until is None
