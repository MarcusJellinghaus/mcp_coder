"""Tests for hub.core.engine: ``stop()`` and hung workers."""

from __future__ import annotations

import threading
import time
from datetime import timedelta
from typing import Any

from mcp_coder.hub.core.actions.base import Action, ActionContext
from mcp_coder.hub.core.cycles.base import CycleContext, Toggle
from mcp_coder.hub.core.model import Cost, RowView
from mcp_coder.hub.core.results import ActionResult, CycleResult
from tests.hub.conftest import EngineFactory, FakeSource, SnapshotRecorder, wait_for

LAUNCH_ON: dict[str, Any] = {
    "launch": {"interactive": True},
    "repos": {"repo": {"interactive": True}},
}
STOP_TIMEOUT = 0.5
MARGIN = 0.5


class SlowStopCycle:
    """Cycle that waits for its stop event, then needs a while to return."""

    name = "cyc"
    cost: Cost = "local"
    interval = timedelta(minutes=1)
    toggle: Toggle = "interactive"

    def __init__(self) -> None:
        self.started = threading.Event()
        self.returned = threading.Event()
        self.stop_seen = False

    def run(self, ctx: CycleContext) -> CycleResult:
        """Wait for stop, then return after 0.3 s."""
        self.started.set()
        self.stop_seen = ctx.stop.wait(5)
        time.sleep(0.3)
        self.returned.set()
        return CycleResult()


class HangingAction:
    """Action run that hangs until ``release`` is set."""

    def __init__(self) -> None:
        self.release = threading.Event()
        self.started = threading.Event()

    def __call__(self, ctx: ActionContext, row: RowView | None) -> ActionResult:
        """Hang, then succeed."""
        del ctx, row
        self.started.set()
        self.release.wait(10)
        return ActionResult(ok=True)


def _global(action_id: str, run: Any) -> Action:
    return Action(
        id=action_id,
        label=action_id,
        order=1,
        scope="global",
        applies=lambda *_: True,
        run=run,
    )


def test_hung_source_blocks_neither_actions_nor_publishes(
    engine_factory: EngineFactory,
) -> None:
    src = FakeSource()
    src.gate.clear()
    recorder = SnapshotRecorder()
    action = _global("ok", lambda _c, _r: ActionResult(ok=True))
    try:
        engine = engine_factory(sources=[src], actions=[action], on_snapshot=recorder)
        engine.start()
        wait_for(lambda: src.polls == 1)
        count = len(recorder.snapshots)
        assert engine.run_action("ok").result(2).ok is True
        assert engine.set_view_mode("all").result(2) is None
        wait_for(lambda: len(recorder.snapshots) > count, 2)
    finally:
        src.gate.set()


def test_stop_sets_the_cycle_stop_event_and_waits_for_the_cycle(
    engine_factory: EngineFactory,
) -> None:
    cycle = SlowStopCycle()
    engine = engine_factory(cycles=[cycle], settings=LAUNCH_ON)
    engine.start()
    assert cycle.started.wait(5)
    engine.stop()
    assert cycle.stop_seen is True
    assert cycle.returned.is_set()


def test_hung_source_and_action_delay_stop_by_at_most_the_timeout(
    engine_factory: EngineFactory,
) -> None:
    src = FakeSource()
    src.gate.clear()
    hang = HangingAction()
    try:
        engine = engine_factory(
            sources=[src],
            actions=[_global("hang", hang)],
            stop_timeout=STOP_TIMEOUT,
        )
        engine.start()
        wait_for(lambda: src.polls == 1)
        engine.run_action("hang")
        assert hang.started.wait(5)
        workers = [t for t in threading.enumerate() if t.name.startswith("hub-")]
        assert workers
        assert all(thread.daemon for thread in workers)
        started = time.monotonic()
        engine.stop()
        assert time.monotonic() - started < STOP_TIMEOUT + MARGIN
    finally:
        src.gate.set()
        hang.release.set()
