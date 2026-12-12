"""Tests for hub.core.engine: busy rows and repo slots of ``run_action``."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from typing import Any

import pytest

from mcp_coder.hub.core.actions.base import Action, ActionContext, ActionScope
from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.model import HubSnapshot, IssueKey, RepoName, RowView
from mcp_coder.hub.core.results import ActionResult, SourceResult
from tests.hub.builders import issue_facts
from tests.hub.conftest import EngineFactory, FakeSource, SnapshotRecorder, wait_for

K1 = ("owner/repo", 1)
K2 = ("owner/repo", 2)
REPO = RepoName("repo")
OTHER = RepoName("other")


class Blocking:
    """Action run that records its context and waits for ``release``."""

    def __init__(self) -> None:
        self.release = threading.Event()
        self.contexts: list[ActionContext] = []
        self._lock = threading.Lock()

    def __call__(self, ctx: ActionContext, row: RowView | None) -> ActionResult:
        """Record, wait, succeed."""
        del row
        with self._lock:
            self.contexts.append(ctx)
        self.release.wait(5)
        return ActionResult(ok=True)

    @property
    def runs(self) -> int:
        """Number of runs started."""
        with self._lock:
            return len(self.contexts)


@pytest.fixture(name="blocking")
def fixture_blocking() -> Iterator[Blocking]:
    """A ``Blocking`` run, released at teardown."""
    block = Blocking()
    yield block
    block.release.set()


def _action(
    action_id: str,
    run: Any,
    scope: ActionScope = "row",
    busy_label: str | None = None,
) -> Action:
    return Action(
        id=action_id,
        label=action_id,
        order=1,
        scope=scope,
        applies=lambda *_: True,
        run=run,
        busy_label=busy_label,
    )


def _ok(_ctx: ActionContext, _row: RowView | None) -> ActionResult:
    return ActionResult(ok=True)


def _start(
    factory: EngineFactory, actions: list[Action]
) -> tuple[HubEngine, FakeSource, SnapshotRecorder]:
    recorder = SnapshotRecorder()
    src = FakeSource(result=SourceResult(issues=issue_facts(1, 2)))
    engine = factory(sources=[src], actions=actions, on_snapshot=recorder)
    engine.start()

    def ready(snapshot: HubSnapshot) -> bool:
        state = snapshot.sources.get("src")
        return len(snapshot.rows) == 2 and state is not None and not state.running

    recorder.wait(ready)
    engine.set_view_mode(engine.snapshot.view_mode.id).result(5)
    return engine, src, recorder


def _busy(snapshot: HubSnapshot, key: IssueKey) -> str | None:
    return next(row.busy for row in snapshot.scope_rows if row.key == key)


def test_busy_marker_shows_at_once_and_clears_after_the_merge(
    engine_factory: EngineFactory, blocking: Blocking
) -> None:
    action = _action("work", blocking, busy_label="working")
    engine, src, recorder = _start(engine_factory, [action])
    polls = src.polls
    future = engine.run_action("work", key=K1)
    wait_for(lambda: blocking.runs == 1)
    snapshot = recorder.wait(lambda s: _busy(s, K1) == "working")
    assert _busy(snapshot, K2) is None
    assert src.polls == polls
    second = engine.run_action("work", key=K1).result(1)
    assert second.ok is False
    assert second.message == "row is busy"
    other_row = engine.run_action("work", key=K2)
    wait_for(lambda: blocking.runs == 2)
    blocking.release.set()
    assert future.result(5).ok is True
    assert other_row.result(5).ok is True
    assert blocking.runs == 2
    assert _busy(engine.snapshot, K1) is None
    assert _busy(engine.snapshot, K2) is None


def test_busy_label_none_shows_no_marker_but_locks_the_row(
    engine_factory: EngineFactory, blocking: Blocking
) -> None:
    action = _action("open", blocking)
    engine, _, _ = _start(engine_factory, [action])
    future = engine.run_action("open", key=K1)
    wait_for(lambda: blocking.runs == 1)
    assert engine.run_action("open", key=K1).result(1).ok is False
    engine.set_view_mode(engine.snapshot.view_mode.id).result(5)
    assert _busy(engine.snapshot, K1) is None
    blocking.release.set()
    assert future.result(5).ok is True
    assert engine.run_action("open", key=K1).result(5).ok is True
    assert blocking.runs == 2


def test_repo_slot(engine_factory: EngineFactory, blocking: Blocking) -> None:
    actions = [
        _action("verify", blocking, "repo"),
        _action("quick", _ok, "repo"),
        _action("row", _ok),
    ]
    engine, _, _ = _start(engine_factory, actions)
    future = engine.run_action("verify", repo=REPO)
    wait_for(lambda: blocking.runs == 1)
    assert blocking.contexts[0].repo == REPO
    for action_id in ("verify", "quick"):
        rejected = engine.run_action(action_id, repo=REPO).result(1)
        assert rejected.ok is False
        assert rejected.message == "repo is busy"
    assert engine.run_action("quick", repo=OTHER).result(5).ok is True
    assert engine.run_action("row", key=K1, repo=REPO).result(5).ok is True
    blocking.release.set()
    assert future.result(5).ok is True
    assert engine.run_action("quick", repo=REPO).result(5).ok is True
    assert blocking.runs == 1


def test_repo_action_without_a_repo_is_rejected(engine_factory: EngineFactory) -> None:
    engine, _, _ = _start(engine_factory, [_action("quick", _ok, "repo")])
    assert engine.run_action("quick").result(5).ok is False
