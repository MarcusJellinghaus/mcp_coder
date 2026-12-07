"""Tests for hub.core.sources.jenkins: finished builds, log label, pending label."""

from __future__ import annotations

import dataclasses
import logging
from collections.abc import Iterable
from datetime import datetime, timedelta
from pathlib import Path
from typing import cast

import pytest

from mcp_coder.hub.core.memory import PendingLabel, RowMemory
from mcp_coder.hub.core.model import RepoName, RepoRef, RepoState
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.results import SourceResult
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.base import PollContext
from mcp_coder.hub.core.sources.jenkins import (
    FINISHED_BUILDS,
    KEEP_FINISHED,
    FinishedBuild,
    JenkinsSource,
    pending_update,
)
from mcp_coder.jenkins_operations.builds import build_end
from mcp_coder.jenkins_operations.client import JenkinsClient, JenkinsError
from mcp_coder.jenkins_operations.log_cache import LogCache
from mcp_coder.jenkins_operations.models import BuildInfo, ExecutorSummary
from tests.hub.conftest import NOW, FakeClock, make_repo_ref, make_snapshot

JOB = "Windows-Agents/Executor"
KEY = ("owner/repo", 5)
NEW_LABEL = "status-07:code-review"
LABEL_LOG = (
    "Started by user\n"
    "Successfully updated issue #5 label: status-06:implementing → "
    f"{NEW_LABEL}\n"
    "Finished: SUCCESS\n"
)
PLAIN_LOG = "Started by user\nFinished: SUCCESS\n"


def _build(
    number: int,
    *,
    status: str = "success",
    label: str = "repo - #5 - implement",
    minutes_ago: int = 10,
    job_path: str = JOB,
) -> BuildInfo:
    folder, _, job_name = job_path.rpartition("/")
    return BuildInfo(
        job_path=job_path,
        folder=folder,
        job_name=job_name,
        number=number,
        status=status,
        timestamp=NOW - timedelta(minutes=minutes_ago),
        duration_ms=None if status in ("running", "unknown") else 1000,
        url=f"https://jenkins/job/{job_path}/{number}/",
        display_name=f"#{number}",
        label=label,
    )


def _end(build: BuildInfo) -> datetime:
    end = build_end(build)
    assert end is not None
    return end


def _ref(name: str, job_path: str | None, order: int = 0) -> RepoRef:
    return dataclasses.replace(make_repo_ref(name, order), executor_job_path=job_path)


class FakeClient:
    """Scripted builds (filtered by the requested paths) and console logs."""

    def __init__(self, builds: Iterable[BuildInfo] = ()) -> None:
        self.builds = list(builds)
        self.logs: dict[tuple[str, int], str | Exception] = {}
        self.downloads: list[tuple[str, int]] = []

    def get_executor_summary(self) -> ExecutorSummary:
        """Return an idle server."""
        return ExecutorSummary(0, 4, 0)

    def get_builds_overview(
        self, paths: Iterable[str], recent_limit: int
    ) -> list[BuildInfo]:
        """Return the scripted builds of ``paths``."""
        del recent_limit
        wanted = set(paths)
        return [b for b in self.builds if b.job_path in wanted]

    def get_console_output(self, job_path: str, build_number: int) -> str:
        """Record the download; return the scripted log (default: label change)."""
        self.downloads.append((job_path, build_number))
        log = self.logs.get((job_path, build_number), LABEL_LOG)
        if isinstance(log, Exception):
            raise log
        return log


class Factory:
    """Client factory: returns ``client``, or raises ``ValueError`` when ``None``."""

    def __init__(self, client: FakeClient | None) -> None:
        self.client = client

    def __call__(self) -> JenkinsClient:
        if self.client is None:
            raise ValueError("Jenkins not configured")
        return cast(JenkinsClient, self.client)


class Mtime:
    """Scripted config.toml mtime."""

    def __init__(self) -> None:
        self.value: float | None = 1.0

    def __call__(self) -> float | None:
        return self.value


class CacheFactory:
    """Log cache factory under ``tmp_path``, counting its calls."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.calls = 0

    def __call__(self) -> LogCache:
        self.calls += 1
        return LogCache(self.root)


@dataclasses.dataclass
class Harness:
    """A source with its fakes."""

    source: JenkinsSource
    client: FakeClient
    factory: Factory
    mtime: Mtime
    cache: CacheFactory
    clock: FakeClock


def _harness(tmp_path: Path, builds: Iterable[BuildInfo] = ()) -> Harness:
    client = FakeClient(builds)
    factory = Factory(client)
    mtime = Mtime()
    cache = CacheFactory(tmp_path / "logs")
    clock = FakeClock()
    source = JenkinsSource(
        client_factory=factory,
        config_mtime=mtime,
        clock=clock,
        log_cache_factory=cache,
    )
    return Harness(source, client, factory, mtime, cache, clock)


def _ctx(
    refs: Iterable[RepoRef] = (), last_fetched: dict[str, datetime] | None = None
) -> PollContext:
    registry = RepoRegistry(refs=tuple(refs) or (_ref("repo", JOB),))
    repos = {
        RepoName(name): RepoState(last_fetched=at)
        for name, at in (last_fetched or {}).items()
    }
    return PollContext(
        repos=registry,
        settings=Settings({}),
        snapshot=make_snapshot(repos=repos),
        active_keys=frozenset(),
        full=False,
    )


def _finished(result: SourceResult) -> tuple[FinishedBuild, ...]:
    value = result.global_facts[FINISHED_BUILDS].value
    assert isinstance(value, tuple)
    return cast(tuple[FinishedBuild, ...], value)


def _pending(build: BuildInfo, label: str = NEW_LABEL) -> PendingLabel:
    return PendingLabel(label, (build.job_path, build.number), _end(build))


def _finish_one(h: Harness) -> tuple[BuildInfo, SourceResult]:
    """Poll build 7 running, then finished; return it and the second result."""
    h.client.builds = [_build(7, status="running")]
    h.source.poll(_ctx())
    done = _build(7)
    h.client.builds = [done]
    return done, h.source.poll(_ctx())


def test_first_poll_is_baseline(tmp_path: Path) -> None:
    h = _harness(tmp_path, [_build(7), _build(6, minutes_ago=30)])

    result = h.source.poll(_ctx())

    assert not h.client.downloads
    assert _finished(result) == ()
    assert result.memory[KEY](RowMemory()).pending_label is None
    assert h.cache.calls == 0


def test_running_to_success_downloads_and_sets_pending_label(tmp_path: Path) -> None:
    h = _harness(tmp_path)

    done, result = _finish_one(h)

    assert h.client.downloads == [(JOB, 7)]
    assert _finished(result) == (FinishedBuild(KEY, done, NEW_LABEL),)
    assert result.global_facts[FINISHED_BUILDS].fetched_at == NOW
    assert result.memory[KEY](RowMemory()) == RowMemory(
        last_build=done, pending_label=_pending(done)
    )


def test_build_appearing_already_finished_is_a_transition(tmp_path: Path) -> None:
    h = _harness(tmp_path)
    h.source.poll(_ctx())

    done = _build(8)
    h.client.builds = [done]
    result = h.source.poll(_ctx())

    assert h.client.downloads == [(JOB, 8)]
    assert _finished(result) == (FinishedBuild(KEY, done, NEW_LABEL),)


def test_unknown_status_is_not_finished(tmp_path: Path) -> None:
    h = _harness(tmp_path, [_build(7, status="running")])
    h.source.poll(_ctx())

    h.client.builds = [_build(7, status="unknown")]
    result = h.source.poll(_ctx())

    assert not h.client.downloads
    assert _finished(result) == ()
    assert result.memory[KEY](RowMemory()).pending_label is None


def test_third_poll_does_not_download_again(tmp_path: Path) -> None:
    h = _harness(tmp_path)
    done, second = _finish_one(h)
    remembered = second.memory[KEY](RowMemory())

    third = h.source.poll(_ctx())

    assert h.client.downloads == [(JOB, 7)]
    assert _finished(third) == (FinishedBuild(KEY, done, NEW_LABEL),)
    assert third.memory[KEY](remembered) == remembered


@pytest.mark.parametrize(
    ("refreshed", "fetched", "kept"),
    [
        (None, None, True),
        (-1, -1, True),
        (None, 1, False),
        (1, None, False),
        (1, -1, False),
        (-1, 1, False),
    ],
    ids=[
        "no-read",
        "both-older",
        "last-fetched-newer",
        "refreshed-newer",
        "refreshed-newer-fetched-older",
        "fetched-newer-refreshed-older",
    ],
)
def test_pending_update_clears_once_read_after_build_end(
    refreshed: int | None, fetched: int | None, kept: bool
) -> None:
    done = _build(7)
    end = _end(done)

    def at(seconds: int | None) -> datetime | None:
        return None if seconds is None else end + timedelta(seconds=seconds)

    memory = RowMemory(pending_label=_pending(done), refreshed_at=at(refreshed))

    updated = pending_update(None, last_fetched=at(fetched))(memory)

    assert updated.pending_label == (_pending(done) if kept else None)


def test_pending_update_keeps_overlay_without_build_end() -> None:
    memory = RowMemory(pending_label=PendingLabel(NEW_LABEL), refreshed_at=NOW)

    assert pending_update(None, last_fetched=NOW)(memory) == memory


def test_pending_update_sets_then_checks_the_new_label() -> None:
    done = _build(7)
    new = FinishedBuild(KEY, done, NEW_LABEL)

    kept = pending_update(new, last_fetched=None)(RowMemory())
    read = pending_update(new, last_fetched=_end(done) + timedelta(seconds=1))(
        RowMemory()
    )

    assert kept.pending_label == _pending(done)
    assert read.pending_label is None


def test_snapshot_last_fetched_clears_overlay_and_drops_key(tmp_path: Path) -> None:
    # pylint: disable=protected-access
    h = _harness(tmp_path)
    done, second = _finish_one(h)
    remembered = second.memory[KEY](RowMemory())
    assert h.source._overlays == {KEY: _end(done)}

    older = h.source.poll(_ctx(last_fetched={"repo": _end(done)}))
    assert older.memory[KEY](remembered) == remembered
    assert KEY in h.source._overlays

    newer = h.source.poll(
        _ctx(last_fetched={"repo": _end(done) + timedelta(seconds=1)})
    )
    assert newer.memory[KEY](remembered).pending_label is None
    assert KEY not in h.source._overlays


def test_newer_build_without_label_change_clears_older_overlay(
    tmp_path: Path,
) -> None:
    # pylint: disable=protected-access
    h = _harness(tmp_path)
    done, second = _finish_one(h)
    remembered = second.memory[KEY](RowMemory())

    newer = _build(8, minutes_ago=2)
    h.client.logs[(JOB, 8)] = PLAIN_LOG
    h.client.builds = [newer, done]
    read_at = _end(newer) + timedelta(seconds=1)
    result = h.source.poll(_ctx(last_fetched={"repo": read_at}))

    assert _finished(result)[-1] == FinishedBuild(KEY, newer, None)
    updated = result.memory[KEY](remembered)
    assert updated.pending_label is None
    assert updated.last_build == newer
    assert KEY not in h.source._overlays


def test_overlay_cleared_after_entry_aged_out(tmp_path: Path) -> None:
    # pylint: disable=protected-access
    h = _harness(tmp_path)
    done, second = _finish_one(h)
    remembered = second.memory[KEY](RowMemory())

    h.clock.advance(KEEP_FINISHED + timedelta(hours=1))
    aged = h.source.poll(_ctx())
    assert _finished(aged) == ()
    assert KEY in h.source._overlays
    assert aged.memory[KEY](remembered) == remembered

    cleared = h.source.poll(
        _ctx(last_fetched={"repo": _end(done) + timedelta(minutes=5)})
    )
    assert cleared.memory[KEY](remembered).pending_label is None
    assert KEY not in h.source._overlays


def test_builds_ended_before_cutoff_after_outage_are_skipped(tmp_path: Path) -> None:
    # pylint: disable=protected-access
    h = _harness(tmp_path, [_build(7, status="running"), _build(8, status="running")])
    h.source.poll(_ctx())

    h.clock.advance(KEEP_FINISHED + timedelta(hours=1))
    old = _build(7)
    recent = dataclasses.replace(_build(8), timestamp=h.clock() - timedelta(minutes=5))
    h.client.builds = [recent, old]
    result = h.source.poll(_ctx())

    assert h.client.downloads == [(JOB, 8)]
    assert _finished(result) == (FinishedBuild(KEY, recent, NEW_LABEL),)
    assert h.source._overlays == {KEY: _end(recent)}
    assert result.memory[KEY](RowMemory()).pending_label == _pending(recent)


def test_job_path_joining_later_is_baseline_first(tmp_path: Path) -> None:
    two_key = ("owner/two", 9)
    old = _build(3, label="two - #9 - plan", job_path="J/Two")
    h = _harness(tmp_path, [old])
    h.source.poll(_ctx([_ref("repo", JOB), _ref("two", None, 1)]))

    refs = [_ref("repo", JOB), _ref("two", "J/Two", 1)]
    joined = h.source.poll(_ctx(refs))

    assert not h.client.downloads
    assert _finished(joined) == ()
    assert joined.memory[two_key](RowMemory()).pending_label is None

    done = _build(4, label="two - #9 - plan", job_path="J/Two", minutes_ago=1)
    h.client.builds = [done, old]
    result = h.source.poll(_ctx(refs))

    assert h.client.downloads == [("J/Two", 4)]
    assert _finished(result) == (FinishedBuild(two_key, done, NEW_LABEL),)
    assert result.memory[two_key](RowMemory()).pending_label == _pending(done)


def test_credentials_removed_then_restored(tmp_path: Path) -> None:
    # pylint: disable=protected-access
    h = _harness(tmp_path)
    done, second = _finish_one(h)
    remembered = second.memory[KEY](RowMemory())

    h.factory.client = None
    h.mtime.value = 2.0
    unread = h.source.poll(_ctx())
    assert FINISHED_BUILDS not in unread.global_facts
    assert set(unread.memory) == {KEY}
    assert unread.memory[KEY](remembered) == remembered
    assert KEY in h.source._overlays

    read = h.source.poll(_ctx(last_fetched={"repo": _end(done) + timedelta(seconds=1)}))
    assert read.memory[KEY](remembered).pending_label is None
    assert KEY not in h.source._overlays

    meanwhile = _build(8, minutes_ago=2)
    h.client.builds = [meanwhile, done]
    h.factory.client = h.client
    h.mtime.value = 3.0
    restored = h.source.poll(_ctx())

    assert h.client.downloads == [(JOB, 7)]
    assert all(f.build != meanwhile for f in _finished(restored))
    assert restored.memory[KEY](RowMemory()).pending_label is None


def test_download_error_logs_warning_and_sets_no_label(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # pylint: disable=protected-access
    h = _harness(tmp_path)
    h.client.logs[(JOB, 7)] = JenkinsError("404 Not Found")

    with caplog.at_level(logging.WARNING, logger="mcp_coder.hub.core.sources.jenkins"):
        done, result = _finish_one(h)

    assert _finished(result) == (FinishedBuild(KEY, done, None),)
    assert result.memory[KEY](RowMemory()).pending_label is None
    assert not h.source._overlays
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert warnings == [f"Console log of {JOB} #7 unavailable: 404 Not Found"]


def test_entry_dropped_two_hours_after_build_end(tmp_path: Path) -> None:
    h = _harness(tmp_path)
    done, _ = _finish_one(h)
    end = _end(done)

    h.clock.advance(end + KEEP_FINISHED - NOW)
    assert _finished(h.source.poll(_ctx())) == (FinishedBuild(KEY, done, NEW_LABEL),)

    h.clock.advance(timedelta(seconds=1))
    assert _finished(h.source.poll(_ctx())) == ()


def test_log_cache_opened_once_across_polls(tmp_path: Path) -> None:
    h = _harness(
        tmp_path,
        [_build(7, status="running"), _build(8, status="running", minutes_ago=5)],
    )
    h.source.poll(_ctx())
    h.client.builds = [_build(7), _build(8, status="running", minutes_ago=5)]
    h.source.poll(_ctx())
    h.client.builds = [_build(7), _build(8, minutes_ago=5)]
    h.source.poll(_ctx())

    assert h.client.downloads == [(JOB, 7), (JOB, 8)]
    assert h.cache.calls == 1
