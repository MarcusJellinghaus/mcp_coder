"""Tests for hub.core.engine: ``run_action``."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from mcp_coder.hub.core.actions.base import Action, ActionContext, ActionScope
from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.model import HubSnapshot, RepoName, RowView
from mcp_coder.hub.core.results import ActionResult, SourceResult
from tests.hub.conftest import (
    EngineFactory,
    FakeSource,
    SnapshotRecorder,
    issue_facts,
    wait_for,
)

K1 = ("owner/repo", 1)
K2 = ("owner/repo", 2)

RunFn = Callable[[ActionContext, RowView | None], ActionResult]


def _action(action_id: str, run: RunFn, scope: ActionScope = "row") -> Action:
    return Action(
        id=action_id,
        label=action_id,
        order=1,
        scope=scope,
        applies=lambda *_: True,
        run=run,
    )


def _start(
    factory: EngineFactory, actions: list[Action], **overrides: Any
) -> tuple[HubEngine, FakeSource]:
    """Start an engine with one source of issues 1 and 2; wait for its rows."""
    recorder = SnapshotRecorder()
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
