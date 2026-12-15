"""Shared fakes and builders for the tests of hub.core.sources.jenkins."""

from __future__ import annotations

import dataclasses
from collections.abc import Iterable
from datetime import datetime, timedelta
from pathlib import Path
from typing import cast

from mcp_coder.hub.core.model import RepoName, RepoRef, RepoState
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.base import PollContext
from mcp_coder.hub.core.sources.jenkins import JenkinsSource
from mcp_coder.hub.core.sources.log_growth import QUIET_AFTER
from mcp_coder.jenkins_operations.client import JenkinsClient
from mcp_coder.jenkins_operations.log_cache import LogCache
from mcp_coder.jenkins_operations.models import BuildInfo, ExecutorSummary
from tests.hub.builders import NOW, make_repo_ref, make_snapshot
from tests.hub.fakes import FakeClock

JOB = "Windows-Agents/Executor"
KEY = ("owner/repo", 5)
NEW_LABEL = "status-07:code-review"
LABEL_LOG = (
    "Started by user\n"
    "Successfully updated issue #5 label: status-06:implementing → "
    f"{NEW_LABEL}\n"
    "Finished: SUCCESS\n"
)


def make_build(
    number: int,
    *,
    status: str = "success",
    label: str = "repo - #5 - implement",
    minutes_ago: int = 10,
    job_path: str = JOB,
) -> BuildInfo:
    """Return a build of ``job_path`` started ``minutes_ago`` before ``NOW``."""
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


def make_ref(name: str, job_path: str | None, order: int = 0) -> RepoRef:
    """Return a repo ref with the given executor job path."""
    return dataclasses.replace(make_repo_ref(name, order), executor_job_path=job_path)


def make_ctx(
    refs: Iterable[RepoRef] = (), last_fetched: dict[str, datetime] | None = None
) -> PollContext:
    """Return a poll context; default registry: repo ``repo`` on ``JOB``."""
    registry = RepoRegistry(refs=tuple(refs) or (make_ref("repo", JOB),))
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


class FakeClient:
    """Scripted summary, builds (filtered by the requested paths) and console logs."""

    def __init__(self, builds: Iterable[BuildInfo] = ()) -> None:
        self.builds = list(builds)
        self.summary = ExecutorSummary(0, 4, 0)
        self.logs: dict[tuple[str, int], str | Exception] = {}
        self.downloads: list[tuple[str, int]] = []
        self.progress: dict[tuple[str, int], tuple[str, int] | Exception] = {}
        self.progress_calls: list[tuple[str, int, int]] = []

    def get_executor_summary(self) -> ExecutorSummary:
        """Return the scripted summary (default: an idle server)."""
        return self.summary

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

    def get_console_progress(
        self, job_path: str, number: int, start: int
    ) -> tuple[str, int, bool]:
        """Record the call; raise or return the scripted ``(text, size)``."""
        self.progress_calls.append((job_path, number, start))
        scripted = self.progress.get((job_path, number), ("", 0))
        if isinstance(scripted, Exception):
            raise scripted
        text, size = scripted
        return text, size, True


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


def make_harness(
    tmp_path: Path,
    builds: Iterable[BuildInfo] = (),
    *,
    quiet_after: timedelta = QUIET_AFTER,
) -> Harness:
    """Return a source wired to fresh fakes; logs are cached under ``tmp_path``."""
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
        capacity_reader=lambda: None,
        quiet_after=quiet_after,
    )
    return Harness(source, client, factory, mtime, cache, clock)
