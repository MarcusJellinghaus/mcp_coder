"""Tests for hub.core.sources.jenkins: requests, build mapping, executors, client cache."""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, cast

import pytest

from mcp_coder.hub.core.memory import RowMemory
from mcp_coder.hub.core.model import Fact, RepoName, RepoRef
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.base import PollContext
from mcp_coder.hub.core.sources.jenkins import (
    BUILD_LIST,
    EXECUTORS,
    POLL_HISTORY,
    RECENT_LIMIT,
    BuildList,
    JenkinsExecutors,
    JenkinsPart,
    JenkinsSource,
    PollHistory,
    build_issue,
)
from mcp_coder.jenkins_operations.client import JenkinsClient
from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.jenkins_operations.log_cache import LogCache
from mcp_coder.jenkins_operations.models import BuildInfo, ExecutorSummary
from tests.hub.builders import NOW, make_repo_ref, make_snapshot
from tests.hub.core.sources.jenkins_fakes import CacheFactory
from tests.hub.fakes import FakeClock

JOB = "Windows-Agents/Executor"
KEY = ("owner/repo", 5)


def _build(  # pylint: disable=too-many-arguments
    number: int,
    *,
    status: str = "success",
    label: str | None = None,
    display_name: str | None = None,
    minutes_ago: int = 0,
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
        display_name=display_name if display_name is not None else f"#{number}",
        label=label,
    )


def _ref(name: str, job_path: str | None, order: int = 0) -> RepoRef:
    return dataclasses.replace(make_repo_ref(name, order), executor_job_path=job_path)


class FakeClient:
    """Records the calls of one poll; returns scripted summary and builds."""

    def __init__(
        self,
        builds: Iterable[BuildInfo] = (),
        summary: ExecutorSummary | None = None,
        error: Exception | None = None,
    ) -> None:
        self.builds = list(builds)
        self.summary = summary or ExecutorSummary(1, 4, 0)
        self.error = error
        self.overview_error: Exception | None = None
        self.calls: list[tuple[Any, ...]] = []
        self.log: str | Exception = "Running on agent-1 in /ws\n"
        self.downloads: list[tuple[str, int]] = []

    def get_console_output(self, job_path: str, build_number: int) -> str:
        """Record the download; raise or return ``log``. Not in ``calls``."""
        self.downloads.append((job_path, build_number))
        if isinstance(self.log, Exception):
            raise self.log
        return self.log

    def get_executor_summary(self) -> ExecutorSummary:
        """Record the call; raise ``error`` when set."""
        self.calls.append(("summary",))
        if self.error is not None:
            raise self.error
        return self.summary

    def get_builds_overview(
        self, paths: Iterable[str], recent_limit: int
    ) -> list[BuildInfo]:
        """Record the paths and limit; raise ``overview_error`` or return the builds."""
        self.calls.append(("overview", list(paths), recent_limit))
        if self.overview_error is not None:
            raise self.overview_error
        return list(self.builds)

    def get_console_progress(
        self, job_path: str, number: int, start: int
    ) -> tuple[str, int, bool]:
        """Return an empty log; not recorded in ``calls``."""
        del job_path, number, start
        return "", 0, True


class Factory:
    """Client factory: returns ``client``, or raises ``ValueError`` when ``None``."""

    def __init__(self, client: FakeClient | None) -> None:
        self.client = client
        self.calls = 0

    def __call__(self) -> JenkinsClient:
        self.calls += 1
        if self.client is None:
            raise ValueError("Jenkins not configured")
        return cast(JenkinsClient, self.client)


class Mtime:
    """Scripted config.toml mtime."""

    def __init__(self) -> None:
        self.value: float | None = 1.0

    def __call__(self) -> float | None:
        return self.value


def _ctx(
    refs: Iterable[RepoRef] = (), settings: dict[str, Any] | None = None
) -> PollContext:
    registry = RepoRegistry(refs=tuple(refs) or (_ref("repo", JOB),))
    return PollContext(
        repos=registry,
        settings=Settings(settings or {}),
        snapshot=make_snapshot(),
        active_keys=frozenset(),
        full=False,
    )


def _no_log_cache() -> LogCache:
    raise AssertionError("pass a log cache under tmp_path")


def _source(
    client: FakeClient | None,
    mtime: Mtime | None = None,
    log_cache_factory: Callable[[], LogCache] = _no_log_cache,
) -> tuple[JenkinsSource, Factory]:
    factory = Factory(client)
    source = JenkinsSource(
        client_factory=factory,
        config_mtime=mtime or Mtime(),
        clock=FakeClock(),
        capacity_reader=lambda: None,
        log_cache_factory=log_cache_factory,
    )
    return source, factory


def _part(result_facts: Any, key: tuple[str, int] = KEY) -> JenkinsPart:
    value = result_facts[key].value
    assert isinstance(value, JenkinsPart)
    return value


def test_source_attributes() -> None:
    source = JenkinsSource()
    assert source.name == "jenkins"
    assert source.cost == "local"
    assert source.interval == timedelta(seconds=10)
    assert source.after == ()
    assert source.enabled(Settings({})) is True


def test_summary_first_then_one_overview_of_distinct_shown_paths() -> None:
    client = FakeClient()
    source, _ = _source(client)
    refs = [
        _ref("a", "J/One", 0),
        _ref("b", "J/Two", 1),
        _ref("c", "J/One", 2),
        _ref("hidden", "J/Three", 3),
        _ref("nojob", None, 4),
    ]

    source.poll(_ctx(refs, {"repos": {"hidden": {"show": False}}}))

    assert client.calls == [
        ("summary",),
        ("overview", ["J/One", "J/Two"], RECENT_LIMIT),
    ]
    assert RECENT_LIMIT == 50


def test_no_paths_no_overview_call() -> None:
    client = FakeClient()
    source, _ = _source(client)

    result = source.poll(_ctx([_ref("repo", None)]))

    assert client.calls == [("summary",)]
    assert not result.facts
    assert result.global_facts[EXECUTORS] == Fact(
        JenkinsExecutors(client.summary, None), NOW
    )


def test_build_issue_from_label() -> None:
    registry = RepoRegistry(refs=(_ref("repo", JOB),))
    build = _build(7, status="running", label="repo - #5 - implement")

    assert build_issue(build, registry) == (KEY, "implement")


def test_build_issue_display_name_fallback() -> None:
    registry = RepoRegistry(refs=(_ref("repo", JOB),))
    build = _build(7, display_name="repo - #5 - implement - #7")

    assert build_issue(build, registry) == (KEY, "implement")


@pytest.mark.parametrize(
    "build",
    [
        _build(7, display_name="repo - main - test"),
        _build(7, display_name="other - #5 - implement - #7"),
        _build(7, label="other - #5 - implement"),
        _build(7),
    ],
    ids=["test-build", "unknown-repo-name", "unknown-repo-label", "unnamed"],
)
def test_build_issue_maps_nothing(build: BuildInfo) -> None:
    registry = RepoRegistry(refs=(_ref("repo", JOB),))

    assert build_issue(build, registry) is None


def test_part_newest_finished_by_step_and_queued() -> None:
    running = _build(12, status="running", label="repo - #5 - implement", minutes_ago=1)
    impl_new = _build(
        11, status="failure", label="repo - #5 - implement", minutes_ago=10
    )
    impl_old = _build(
        9, status="success", label="repo - #5 - implement", minutes_ago=30
    )
    plan = _build(8, status="success", label="repo - #5 - plan", minutes_ago=40)
    unknown = _build(10, status="unknown", label="repo - #5 - review", minutes_ago=20)
    client = FakeClient(
        [running, impl_new, unknown, impl_old, plan],
        ExecutorSummary(2, 4, 1, ("repo - #5 - review",)),
    )
    source, _ = _source(client)

    result = source.poll(_ctx())

    assert result.facts[KEY] == Fact(
        JenkinsPart(
            newest=running,
            finished_by_step={"implement": impl_new, "plan": plan},
            queued=frozenset({"review"}),
            running=running,
        ),
        NOW,
    )


def test_builds_of_unknown_repos_and_test_builds_give_no_facts(
    tmp_path: Path,
) -> None:
    client = FakeClient(
        [
            _build(1, display_name="repo - main - test"),
            _build(2, label="other - #5 - implement"),
        ]
    )
    source, _ = _source(client, log_cache_factory=CacheFactory(tmp_path))

    result = source.poll(_ctx())

    assert not result.facts
    assert not result.memory


def test_queue_only_key_has_part_without_memory() -> None:
    client = FakeClient(summary=ExecutorSummary(4, 4, 1, ("repo - #5 - implement",)))
    source, _ = _source(client)

    result = source.poll(_ctx())

    assert result.facts[KEY] == Fact(
        JenkinsPart(
            newest=None,
            finished_by_step={},
            queued=frozenset({"implement"}),
            running=None,
        ),
        NOW,
    )
    assert KEY not in result.memory


def test_unnamed_running_build_with_label_maps_and_oldest_waits() -> None:
    older = _build(20, status="running", label="repo - #5 - implement", minutes_ago=5)
    newer = _build(21, status="running", label="repo - #6 - plan", minutes_ago=2)
    named = _build(
        19,
        status="running",
        display_name="repo - #7 - review - #19",
        minutes_ago=30,
    )
    client = FakeClient([newer, older, named])
    source, _ = _source(client)

    result = source.poll(_ctx())

    assert _part(result.facts).newest == older
    assert _part(result.facts, ("owner/repo", 6)).newest == newer
    executors = result.global_facts[EXECUTORS].value
    assert isinstance(executors, JenkinsExecutors)
    assert executors.waiting == older


def test_build_list_holds_paths_and_every_build_of_the_overview(
    tmp_path: Path,
) -> None:
    mapped = _build(12, status="running", label="repo - #5 - implement")
    unnamed = _build(13, status="running", minutes_ago=1)
    test_build = _build(14, display_name="repo - main - test", job_path="J/Two")
    client = FakeClient([mapped, unnamed, test_build])
    source, _ = _source(client, log_cache_factory=CacheFactory(tmp_path))

    result = source.poll(_ctx([_ref("repo", JOB, 0), _ref("b", "J/Two", 1)]))

    assert result.global_facts[BUILD_LIST] == Fact(
        BuildList((JOB, "J/Two"), (mapped, unnamed, test_build)), NOW
    )


def test_memory_function_sets_last_build() -> None:
    newest = _build(12, status="running", label="repo - #5 - implement")
    older = _build(11, label="repo - #5 - implement", minutes_ago=10)
    previous = _build(3)
    client = FakeClient([newest, older])
    source, _ = _source(client)

    result = source.poll(_ctx())

    updated = result.memory[KEY](RowMemory(last_build=previous, busy="x"))
    assert updated == RowMemory(last_build=newest, busy="x")


def test_not_configured_gives_executors_none_without_error() -> None:
    mtime = Mtime()
    source, factory = _source(None, mtime)

    first = source.poll(_ctx())
    second = source.poll(_ctx())

    for result in (first, second):
        assert result.global_facts == {EXECUTORS: Fact(None, NOW)}
        assert not result.facts
        assert not result.memory
    assert factory.calls == 1

    mtime.value = 2.0
    source.poll(_ctx())
    assert factory.calls == 2


def test_client_reused_while_mtime_unchanged() -> None:
    mtime = Mtime()
    source, factory = _source(FakeClient(), mtime)

    source.poll(_ctx())
    source.poll(_ctx())
    assert factory.calls == 1

    mtime.value = None
    source.poll(_ctx())
    assert factory.calls == 2


def test_credentials_removed_then_restored_resets_baseline() -> None:
    # pylint: disable=protected-access
    first = _build(1, label="repo - #5 - implement")
    second = _build(2, label="repo - #5 - implement")
    client = FakeClient([first])
    mtime = Mtime()
    source, factory = _source(client, mtime)

    assert source._previous is None
    assert source._previous_paths == frozenset()
    source.poll(_ctx())
    assert source._previous == [first]
    assert source._previous_paths == frozenset({JOB})

    factory.client = None
    mtime.value = 2.0
    source.poll(_ctx())
    assert source._previous is None
    assert source._previous_paths == frozenset()

    client.builds = [second]
    factory.client = client
    mtime.value = 3.0
    source.poll(_ctx())
    assert source._previous == [second]
    assert source._previous_paths == frozenset({JOB})
    assert factory.calls == 3


def test_jenkins_error_propagates() -> None:
    # pylint: disable=protected-access
    client = FakeClient(error=JenkinsError("Failed to read Jenkins executors: 500"))
    source, _ = _source(client)

    with pytest.raises(JenkinsError, match="executors"):
        source.poll(_ctx())
    assert source._previous is None


def test_clock_time_on_facts() -> None:
    clock = FakeClock(NOW + timedelta(hours=1))
    source = JenkinsSource(
        client_factory=Factory(FakeClient([_build(1, label="repo - #5 - plan")])),
        config_mtime=Mtime(),
        clock=clock,
        capacity_reader=lambda: None,
    )

    result = source.poll(_ctx())

    later: datetime = NOW + timedelta(hours=1)
    assert result.facts[KEY].fetched_at == later
    assert result.global_facts[EXECUTORS].fetched_at == later


def test_repo_name_in_label_is_the_config_section() -> None:
    ref = dataclasses.replace(
        _ref("coder", JOB), full_name="Owner/MCP-Coder", name=RepoName("coder")
    )
    client = FakeClient([_build(1, label="coder - #9 - plan")])
    source, _ = _source(client)

    result = source.poll(_ctx([ref]))

    assert set(result.facts) == {("Owner/MCP-Coder", 9)}


class CapacityReader:
    """Scripted executor capacity reader, counting its calls."""

    def __init__(self, value: int | None = 2, error: Exception | None = None) -> None:
        self.value = value
        self.error = error
        self.calls = 0

    def __call__(self) -> int | None:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.value


def _capacity_source(
    client: FakeClient | None, reader: CapacityReader, mtime: Mtime | None = None
) -> JenkinsSource:
    return JenkinsSource(
        client_factory=Factory(client),
        config_mtime=mtime or Mtime(),
        clock=FakeClock(),
        capacity_reader=reader,
    )


def _executors(result: Any) -> JenkinsExecutors:
    value = result.global_facts[EXECUTORS].value
    assert isinstance(value, JenkinsExecutors)
    return value


def test_capacity_published_on_executors() -> None:
    source = _capacity_source(FakeClient(), CapacityReader(2))

    result = source.poll(_ctx())

    assert _executors(result).capacity == 2


def test_capacity_invalid_reads_as_none() -> None:
    reader = CapacityReader(error=ValueError("executor_capacity must be an integer"))
    source = _capacity_source(FakeClient(), reader)

    result = source.poll(_ctx())

    assert _executors(result).capacity is None
    assert reader.calls == 1


def test_capacity_read_once_per_config_mtime() -> None:
    reader = CapacityReader(2)
    mtime = Mtime()
    source = _capacity_source(FakeClient(), reader, mtime)

    source.poll(_ctx())
    source.poll(_ctx())
    assert reader.calls == 1

    reader.value = 3
    mtime.value = 2.0
    result = source.poll(_ctx())

    assert reader.calls == 2
    assert _executors(result).capacity == 3


class FakeTimer:
    """Returns the scripted readings in turn, in seconds."""

    def __init__(self, *readings: float) -> None:
        self.readings = list(readings)

    def __call__(self) -> float:
        return self.readings.pop(0)


def _timed_source(
    client: FakeClient, timer: FakeTimer, mtime: Mtime | None = None
) -> tuple[JenkinsSource, Factory]:
    factory = Factory(client)
    source = JenkinsSource(
        client_factory=factory,
        config_mtime=mtime or Mtime(),
        clock=FakeClock(),
        capacity_reader=lambda: None,
        timer=timer,
    )
    return source, factory


def _polls(result: Any) -> PollHistory:
    polls = _executors(result).polls
    assert polls is not None
    return polls


def test_summary_time_published_in_poll_history() -> None:
    source, _ = _timed_source(FakeClient(), FakeTimer(0.000, 0.045))

    result = source.poll(_ctx())

    assert _polls(result).values == (45.0,)


def test_failed_summary_appended_to_the_published_history() -> None:
    client = FakeClient()
    source, _ = _timed_source(client, FakeTimer(0.000, 0.045, 1.0))
    history = _polls(source.poll(_ctx()))

    client.error = JenkinsError("Failed to read Jenkins executors: 500")
    with pytest.raises(JenkinsError):
        source.poll(_ctx())

    assert history.values == (45.0, None)


def test_failed_overview_counts_as_failed_poll_without_time() -> None:
    client = FakeClient()
    source, _ = _timed_source(client, FakeTimer(0.000, 0.045, 1.000, 1.030))
    history = _polls(source.poll(_ctx()))

    client.overview_error = JenkinsError("Failed to read builds: 502")
    with pytest.raises(JenkinsError, match="builds"):
        source.poll(_ctx())

    assert history.values == (45.0, None)


def test_only_the_newest_polls_are_kept() -> None:
    readings = [r for i in range(POLL_HISTORY + 1) for r in (0.0, (i + 1) / 1000)]
    source, _ = _timed_source(FakeClient(), FakeTimer(*readings))

    for _ in range(POLL_HISTORY + 1):
        result = source.poll(_ctx())

    values = _polls(result).values
    assert POLL_HISTORY == 30
    assert len(values) == POLL_HISTORY
    assert values[0] == pytest.approx(2.0)
    assert values[-1] == pytest.approx(31.0)


def test_client_rebuild_clears_the_history() -> None:
    mtime = Mtime()
    source, factory = _timed_source(
        FakeClient(), FakeTimer(0.0, 0.045, 1.0, 1.020), mtime
    )
    history = _polls(source.poll(_ctx()))

    mtime.value = 2.0
    result = source.poll(_ctx())

    assert factory.calls == 2
    assert _polls(result) is history
    assert history.values == pytest.approx((20.0,))


def test_capacity_not_configured_still_executors_none() -> None:
    source = _capacity_source(None, CapacityReader(2))

    result = source.poll(_ctx())

    assert result.global_facts == {EXECUTORS: Fact(None, NOW)}


def _named_build(job_path: str = JOB) -> BuildInfo:
    """Return a finished build that got an agent, so its log is read for nodes."""
    return _build(7, display_name="repo - main - test", job_path=job_path)


def test_repo_nodes_of_shown_and_hidden_repos(tmp_path: Path) -> None:
    client = FakeClient([_named_build()])
    source, _ = _source(client, log_cache_factory=CacheFactory(tmp_path))
    refs = [
        _ref("shown", JOB, 0),
        _ref("hidden_shared", JOB, 1),
        _ref("hidden_own", "J/Own", 2),
        _ref("nojob", None, 3),
    ]
    hidden = {"show": False}

    result = source.poll(
        _ctx(refs, {"repos": {"hidden_shared": hidden, "hidden_own": hidden}})
    )

    agents = frozenset({"agent-1"})
    assert _executors(result).repo_nodes == (
        (RepoName("shown"), agents),
        (RepoName("hidden_shared"), agents),
        (RepoName("hidden_own"), None),
    )


def test_second_poll_downloads_nothing(tmp_path: Path) -> None:
    client = FakeClient([_named_build()])
    source, _ = _source(client, log_cache_factory=CacheFactory(tmp_path))

    source.poll(_ctx())
    result = source.poll(_ctx())

    assert client.downloads == [(JOB, 7)]
    assert _executors(result).repo_nodes == (
        (RepoName("repo"), frozenset({"agent-1"})),
    )


def test_failed_log_download_does_not_fail_the_poll(tmp_path: Path) -> None:
    client = FakeClient([_named_build()])
    client.log = JenkinsError("Failed to read the log: 404")
    source, _ = _source(client, log_cache_factory=CacheFactory(tmp_path))

    result = source.poll(_ctx())

    assert _executors(result).repo_nodes == ((RepoName("repo"), None),)
