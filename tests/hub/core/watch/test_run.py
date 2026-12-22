"""Tests for hub.core.watch.run: the latest-wins slot and the watch loop."""

from __future__ import annotations

import io
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.config.label_config import load_label_catalogue
from mcp_coder.hub.core.engine import RegistryProvider
from mcp_coder.hub.core.model import HubSnapshot, IssueKey
from mcp_coder.hub.core.rate_budget import utc_now
from mcp_coder.hub.core.watch import builds as builds_module
from mcp_coder.hub.core.watch import run as run_module
from mcp_coder.hub.core.watch.epic_watch import EpicWatch
from mcp_coder.hub.core.watch.options import Entry, WatchOptions
from mcp_coder.hub.core.watch.run import LatestSnapshot, run_watch
from mcp_coder.hub.core.watch.step import StepOutput, Watch
from mcp_coder.jenkins_operations.log_cache import LogCache
from tests.hub.builders import NOW, make_registry, make_snapshot

KEY: IssueKey = ("owner/repo", 43)
EPIC: IssueKey = ("owner/repo", 9)


class FakeScope:
    """Records ``set_keys`` calls into the shared event list."""

    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.calls: list[list[IssueKey]] = []

    def set_keys(self, keys: Iterable[IssueKey]) -> frozenset[IssueKey]:
        self.calls.append(list(keys))
        self.events.append("set_keys")
        return frozenset()


class FakeEngine:
    """Records ``start`` and ``stop`` into the shared event list."""

    def __init__(self, events: list[str]) -> None:
        self.events = events

    def start(self) -> None:
        self.events.append("start")

    def stop(self) -> None:
        self.events.append("stop")


class Factory:
    """Engine factory recording its keywords; emits ``initial`` at once."""

    def __init__(self, initial: HubSnapshot | None = None) -> None:
        self.events: list[str] = []
        self.engine = FakeEngine(self.events)
        self.scope = FakeScope(self.events)
        self.initial = initial
        self.kwargs: dict[str, Any] = {}
        self.on_snapshot: Callable[[HubSnapshot], None] | None = None

    def __call__(  # pylint: disable=too-many-arguments
        self,
        on_snapshot: Callable[[HubSnapshot], None],
        *,
        registry_provider: RegistryProvider | None = None,
        clock: Callable[[], datetime] = utc_now,
        quiet_after: timedelta = timedelta(0),
        log_cache: LogCache | None = None,
    ) -> tuple[FakeEngine, FakeScope]:
        self.on_snapshot = on_snapshot
        self.kwargs = {
            "registry_provider": registry_provider,
            "clock": clock,
            "quiet_after": quiet_after,
            "log_cache": log_cache,
        }
        if self.initial is not None:
            on_snapshot(self.initial)
        return self.engine, self.scope


class ScriptedWatch:
    """Stands in for ``Watch``: returns scripted outputs, records the steps."""

    outputs: list[StepOutput | Exception] = []
    steps: list[HubSnapshot | None] = []

    def __init__(self, options: WatchOptions, **kwargs: Any) -> None:
        del options, kwargs

    def step(self, snapshot: HubSnapshot | None, now: datetime) -> StepOutput:
        del now
        ScriptedWatch.steps.append(snapshot)
        outcome = ScriptedWatch.outputs.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.fixture(name="scripted")
def fixture_scripted(monkeypatch: pytest.MonkeyPatch) -> type[ScriptedWatch]:
    """Make the loop's watch (every mode) a ``ScriptedWatch`` with empty scripts."""
    ScriptedWatch.outputs = []
    ScriptedWatch.steps = []
    monkeypatch.setattr(run_module, "create_watch", ScriptedWatch)
    return ScriptedWatch


def _run(
    options: WatchOptions,
    factory: Factory,
    tmp_path: Path,
    out: io.StringIO | None = None,
    err: io.StringIO | None = None,
) -> int:
    return run_watch(
        options,
        out=out if out is not None else io.StringIO(),
        err=err if err is not None else io.StringIO(),
        clock=lambda: NOW,
        engine_factory=factory,
        log_cache=LogCache(tmp_path / "cache"),
        registry_provider=lambda: (make_registry("repo"), None),
        poll_seconds=0.01,
    )


ISSUE = WatchOptions(mode="issue", entries=(Entry("", KEY),))


def test_latest_snapshot_keeps_only_the_newest() -> None:
    slot = LatestSnapshot()
    first, second = make_snapshot(), make_snapshot(taken_at=NOW)
    slot.put(first)
    slot.put(second)

    assert slot.take(0.01) is second
    assert slot.take(0.01) is None


def test_run_watch_sets_keys_before_start_and_stops(
    scripted: type[ScriptedWatch], tmp_path: Path
) -> None:
    snapshot = make_snapshot()
    factory = Factory(initial=snapshot)
    scripted.outputs = [StepOutput(), StepOutput(), StepOutput(exit_code=3)]

    assert _run(ISSUE, factory, tmp_path) == 3

    assert factory.events == ["set_keys", "start", "stop"]
    assert factory.scope.calls == [[KEY]]
    # The first step gets the snapshot; the timeout steps repeat it.
    assert scripted.steps == [snapshot, snapshot, snapshot]
    assert factory.kwargs["quiet_after"] == ISSUE.stall
    assert isinstance(factory.kwargs["log_cache"], LogCache)


def test_run_watch_steps_on_timeout_without_a_snapshot(
    scripted: type[ScriptedWatch], tmp_path: Path
) -> None:
    factory = Factory()
    scripted.outputs = [StepOutput(), StepOutput(exit_code=0)]

    assert _run(ISSUE, factory, tmp_path) == 0

    assert scripted.steps == [None, None]


def test_run_watch_writes_lines_in_order(
    scripted: type[ScriptedWatch], tmp_path: Path
) -> None:
    factory = Factory()
    out, err = io.StringIO(), io.StringIO()
    scripted.outputs = [
        StepOutput(lines=("a", "b")),
        StepOutput(lines=("c",), errors=("e",), exit_code=2),
    ]

    assert _run(ISSUE, factory, tmp_path, out, err) == 2

    assert out.getvalue() == "a\nb\nc\n"
    assert err.getvalue() == "e\n"


def test_run_watch_applies_new_keys(
    scripted: type[ScriptedWatch], tmp_path: Path
) -> None:
    factory = Factory()
    scripted.outputs = [StepOutput(keys=frozenset({KEY})), StepOutput(exit_code=0)]

    _run(ISSUE, factory, tmp_path)

    assert factory.scope.calls == [[KEY], [KEY]]


def test_run_watch_stops_the_engine_when_a_step_raises(
    scripted: type[ScriptedWatch], tmp_path: Path
) -> None:
    factory = Factory()
    scripted.outputs = [RuntimeError("boom")]

    with pytest.raises(RuntimeError, match="boom"):
        _run(ISSUE, factory, tmp_path)

    assert factory.events == ["set_keys", "start", "stop"]


def test_mode_all_watches_no_keys(
    scripted: type[ScriptedWatch], tmp_path: Path
) -> None:
    factory = Factory()
    scripted.outputs = [StepOutput(exit_code=0)]

    _run(WatchOptions(mode="all"), factory, tmp_path)

    assert factory.scope.calls == [[]]


def test_mode_epic_watches_the_epic_key(
    scripted: type[ScriptedWatch], tmp_path: Path
) -> None:
    factory = Factory()
    scripted.outputs = [StepOutput(exit_code=0)]

    _run(WatchOptions(mode="epic", epic=EPIC), factory, tmp_path)

    assert factory.scope.calls == [[EPIC]]


def test_create_watch_picks_the_epic_watch_for_mode_epic(tmp_path: Path) -> None:
    kwargs: dict[str, Any] = {
        "log_cache": LogCache(tmp_path / "cache"),
        "labels": load_label_catalogue(),
        "registry": make_registry("repo"),
    }

    epic = run_module.create_watch(WatchOptions(mode="epic", epic=EPIC), **kwargs)
    issue = run_module.create_watch(ISSUE, **kwargs)

    assert isinstance(epic, EpicWatch)
    assert type(issue) is Watch
    with pytest.raises(ValueError, match="epic"):
        run_module.create_watch(WatchOptions(mode="epic"), **kwargs)


class _LogClient:
    """Stands in for ``JenkinsClient``: the log text names the build."""

    def get_console_output(self, job_path: str, build_number: int) -> str:
        return f"{job_path} #{build_number}"


def test_default_log_fetch_creates_the_client_on_first_use(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    created: list[_LogClient] = []

    def factory() -> _LogClient:
        created.append(_LogClient())
        return created[-1]

    monkeypatch.setattr(builds_module, "create_jenkins_client", factory)
    kwargs: dict[str, Any] = {
        "log_cache": LogCache(tmp_path / "cache"),
        "labels": load_label_catalogue(),
        "registry": make_registry("repo"),
    }

    watch = run_module.create_watch(ISSUE, **kwargs)

    assert not created
    assert watch.fetch_log("J", 7) == "J #7"
    assert watch.fetch_log("J", 8) == "J #8"
    assert len(created) == 1


def test_create_watch_passes_the_log_fetch(tmp_path: Path) -> None:
    def fetch(job_path: str, number: int) -> str:
        return f"{job_path} {number}"

    kwargs: dict[str, Any] = {
        "log_cache": LogCache(tmp_path / "cache"),
        "labels": load_label_catalogue(),
        "registry": make_registry("repo"),
        "fetch_log": fetch,
    }

    issue = run_module.create_watch(ISSUE, **kwargs)
    epic = run_module.create_watch(WatchOptions(mode="epic", epic=EPIC), **kwargs)

    assert type(issue) is Watch
    assert isinstance(epic, EpicWatch)
    assert issue.fetch_log is fetch
    assert epic.fetch_log is fetch
