"""Scenario harness for the watch: a real headless engine over fake services.

The real ``JenkinsSource`` reads a ``FakeJenkins`` client and the real
``IssueCacheSource`` reads scripted issues through the ``G2`` fakes; only
``pr_health`` and ``sessions`` are ``FakeSource``s. Every time comes from a
``FakeClock``: the issue cache's ``last_checked`` returns it, so
``last_fetched`` follows the fake clock and no wall-clock time or real
GitHub / Jenkins call is used.
"""

from __future__ import annotations

import json
import re
import threading
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, cast

import pytest

from mcp_coder.config.label_config import load_label_catalogue
from mcp_coder.hub.core.app import WatchScope, build_watch_engine
from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.model import HubSnapshot, IssueKey
from mcp_coder.hub.core.repos import RepoName, RepoRef, RepoRegistry
from mcp_coder.hub.core.settings import SETTINGS_VERSION, SETTINGS_VERSION_KEY
from mcp_coder.hub.core.sources import issue_cache
from mcp_coder.hub.core.sources.base import FactSource
from mcp_coder.hub.core.sources.issue_cache import IssueCacheSource
from mcp_coder.hub.core.sources.jenkins import BUILD_LIST, JenkinsSource
from mcp_coder.hub.core.watch.options import Entry, WatchOptions
from mcp_coder.hub.core.watch.run import create_watch
from mcp_coder.jenkins_operations.client import JenkinsClient
from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.jenkins_operations.log_cache import LogCache
from mcp_coder.jenkins_operations.models import BuildInfo, ExecutorSummary
from mcp_coder.mcp_workspace_github import IssueData, RepoIdentifier
from tests.hub.builders import NOW, make_issue, make_ref
from tests.hub.core.sources.test_issue_cache import G2
from tests.hub.fakes import FakeClock, FakeSource, SnapshotRecorder

JOB = "Windows-Agents/Executor"
MCP_CODER = "me/mcp_coder"
OTHER = "owner/repo"
KEY = (MCP_CODER, 43)
START = NOW
MINUTE = timedelta(minutes=1)


def _ref(name: str, full_name: str, order: int) -> RepoRef:
    return RepoRef(
        name=RepoName(name),
        full_name=full_name,
        repo_url=f"https://github.com/{full_name}",
        executor_job_path=JOB,
        order=order,
        auto_merge=False,
        update_issue_labels=True,
        post_issue_comments=True,
    )


REGISTRY = RepoRegistry(refs=(_ref("mcp_coder", MCP_CODER, 0), _ref("other", OTHER, 1)))


def issue_entry(number: int = 43) -> Entry:
    """Return the unnamed entry of mode ``issue`` for issue ``number`` of ``mcp_coder``."""
    return Entry("", (MCP_CODER, number))


def make_build(  # pylint: disable=too-many-arguments
    number: int,
    *,
    status: str = "success",
    issue: int = 43,
    step: str = "implement",
    repo: str = "mcp_coder",
    minutes_ago: float = 30,
    minutes: float = 10,
) -> BuildInfo:
    """Return a build ``<repo> - #<issue> - <step> - #<n>`` of ``JOB``.

    It started ``minutes_ago`` before ``START`` and ran ``minutes`` (no
    duration while running).
    """
    folder, _, job_name = JOB.rpartition("/")
    running = status in ("running", "unknown")
    return BuildInfo(
        job_path=JOB,
        folder=folder,
        job_name=job_name,
        number=number,
        status=status,
        timestamp=START - timedelta(minutes=minutes_ago),
        duration_ms=None if running else int(minutes * 60_000),
        url=f"https://jenkins/job/{JOB}/{number}/",
        display_name=f"{repo} - #{issue} - {step} - #{number}",
        label=f"{repo} - #{issue} - {step}",
    )


class FakeJenkins:
    """Scripted executors, builds, console logs and progress; a settable error."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.builds: list[BuildInfo] = []
        self.summary = ExecutorSummary(0, 4, 0)
        self.logs: dict[tuple[str, int], str] = {}
        self.progress: dict[tuple[str, int], tuple[str, int]] = {}
        self.error: str | None = None

    def _check(self) -> None:
        if self.error is not None:
            raise JenkinsError(self.error)

    def put(self, build: BuildInfo) -> None:
        """Add ``build``, replacing a listed build of the same number."""
        with self._lock:
            self.builds = [b for b in self.builds if b.number != build.number]
            self.builds.append(build)

    def remove(self, number: int) -> None:
        """Drop the listed build ``number``."""
        with self._lock:
            self.builds = [b for b in self.builds if b.number != number]

    def finish(self, number: int, status: str, end: datetime, log: str = "") -> None:
        """End the listed build ``number`` with ``status`` at ``end``; script its log."""
        with self._lock:
            build = next(b for b in self.builds if b.number == number)
            ms = int((end - build.timestamp).total_seconds() * 1000)
            self.logs[(build.job_path, number)] = log
        self.put(replace(build, status=status, duration_ms=ms))

    def get_executor_summary(self) -> ExecutorSummary:
        """Raise the scripted error, else return the summary."""
        with self._lock:
            self._check()
            return self.summary

    def get_builds_overview(
        self, paths: Iterable[str], recent_limit: int
    ) -> list[BuildInfo]:
        """Return the scripted builds of ``paths``."""
        del recent_limit
        wanted = set(paths)
        with self._lock:
            self._check()
            return [b for b in self.builds if b.job_path in wanted]

    def get_console_output(self, job_path: str, build_number: int) -> str:
        """Return the scripted log (default: empty)."""
        with self._lock:
            self._check()
            return self.logs.get((job_path, build_number), "")

    def get_console_progress(
        self, job_path: str, number: int, start: int
    ) -> tuple[str, int, bool]:
        """Return the scripted ``(text, size)`` (default: empty)."""
        del start
        with self._lock:
            self._check()
            text, size = self.progress.get((job_path, number), ("", 0))
            return text, size, True


@dataclass
class IssueCache(G2):
    """``G2`` with a fake-clock ``last_checked`` and settable failures.

    ``issues`` holds the cached issues per section; ``error`` makes every
    read raise; a section in ``failed_repos`` fails its build.
    """

    clock: FakeClock = field(default_factory=FakeClock)
    issues: dict[str, dict[int, IssueData]] = field(default_factory=dict)
    error: str | None = None
    failed_repos: set[str] = field(default_factory=set)

    def build_cached(
        self,
        repo_names: list[str],
        sessions: Any = None,
        force_refresh: bool = False,
        extra_issues: Any = None,
    ) -> tuple[dict[str, dict[int, IssueData]], set[str]]:
        """Return the section's scripted issues; raise or fail as scripted."""
        del sessions, force_refresh, extra_issues
        if self.error is not None:
            raise RuntimeError(self.error)
        name = repo_names[0]
        ref = REGISTRY.by_name(name)
        assert ref is not None
        if name in self.failed_repos:
            return {}, {ref.full_name}
        return {ref.full_name: dict(self.issues.get(name, {}))}, set()

    def last_checked(self, repo: RepoIdentifier) -> datetime | None:
        """Return the fake clock's time."""
        del repo
        return self.clock()

    def set_issue(  # pylint: disable=too-many-arguments
        self,
        number: int = 43,
        labels: Sequence[str] = (),
        *,
        section: str = "mcp_coder",
        state: str = "open",
        assignees: Sequence[str] = (),
        blocked_by: Sequence[tuple[str, int, str]] = (),
        blocked_by_open: int | None = None,
    ) -> None:
        """Put issue ``number`` with ``labels`` into the section's cache.

        ``blocked_by``: native blocker refs ``(owner/repo, number, state)``;
        ``blocked_by_open`` defaults to the number of open ones.
        """
        ref = REGISTRY.by_name(section)
        assert ref is not None
        issue = make_issue(
            number, repo=ref.full_name, labels=labels, state=state, assignees=assignees
        )
        if blocked_by:
            cast(dict[str, Any], issue)["blocked_by"] = [
                make_ref(repo, n, ref_state) for repo, n, ref_state in blocked_by
            ]
        if blocked_by_open is None:
            blocked_by_open = sum(s == "open" for _, _, s in blocked_by)
        issue["blocked_by_open"] = blocked_by_open
        self.issues.setdefault(section, {})[number] = issue


_STAMP = re.compile(r"^\[\d\d:\d\d:\d\d\] ")
_LISTED = re.compile(r"listed \d\d:\d\d:\d\d")
_LOG_TIME = re.compile(r"_\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d\.txt")


def waiting_since(at: datetime) -> str:
    """Return the ``; waiting since HH:MM`` end of a ``waiting:`` line (local time)."""
    return f"; waiting since {at.astimezone():%H:%M}"


def normalise(line: str) -> str:
    """Replace the line's time stamps by the contract's placeholders."""
    line = _STAMP.sub("[HH:MM:SS] ", line)
    line = _LISTED.sub("listed HH:MM:SS", line)
    return _LOG_TIME.sub("_<YYYY-MM-DD_HH-MM-SS>.txt", line)


class WatchHarness:  # pylint: disable=too-many-instance-attributes
    """A ``Watch`` fed by a real headless engine over the fakes."""

    def __init__(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        options: WatchOptions,
        *,
        hub_json: Mapping[str, Any] | None = None,
    ) -> None:
        self.options = options
        self.clock = FakeClock(START)
        self.jenkins = FakeJenkins()
        self.cache = IssueCache(clock=self.clock, sessions=[])
        monkeypatch.setattr(
            issue_cache, "build_cached_issues_by_repo", self.cache.build_cached
        )
        monkeypatch.setattr(
            issue_cache, "get_issue_cache_last_checked", self.cache.last_checked
        )
        monkeypatch.setattr(
            issue_cache, "get_authenticated_username", self.cache.get_username
        )
        monkeypatch.setattr(
            issue_cache, "load_sessions_strict", self.cache.load_sessions
        )
        self.pr_health = FakeSource("pr_health", interval=MINUTE)
        self.sessions = FakeSource("sessions", interval=MINUTE)
        self.log_cache = LogCache(tmp_path / "cache")
        self.settings_path = tmp_path / "hub.json"
        saved = {SETTINGS_VERSION_KEY: SETTINGS_VERSION, **(hub_json or {})}
        self.settings_path.write_text(json.dumps(saved), encoding="utf-8")
        self.recorder = SnapshotRecorder()
        self.out: list[str] = []
        self.err: list[str] = []
        self.exit_code: int | None = None
        self.key_sets: list[frozenset[IssueKey]] = []
        """Every ``StepOutput.keys`` the watch asked for, in order."""
        self._engine: HubEngine | None = None
        self._scope: WatchScope | None = None
        self._frozen_list: datetime | None = None
        self.watch = create_watch(
            options,
            log_cache=self.log_cache,
            labels=load_label_catalogue(),
            registry=REGISTRY,
            fetch_log=self.jenkins.get_console_output,
        )

    def _sources(self, scope: WatchScope) -> list[FactSource]:
        return [
            IssueCacheSource(keys=scope.keys, launch_preview=False),
            self.sessions,
            self.pr_health,
            JenkinsSource(
                client_factory=lambda: cast(JenkinsClient, self.jenkins),
                config_mtime=lambda: 0.0,
                clock=self.clock,
                log_cache_factory=lambda: self.log_cache,
                capacity_reader=lambda: None,
                quiet_after=self.options.stall,
            ),
        ]

    @property
    def engine(self) -> HubEngine:
        """The started engine."""
        assert self._engine is not None
        return self._engine

    def start(self) -> None:
        """Build and start the engine, then step on its first snapshot."""
        engine, scope = build_watch_engine(
            self.recorder,
            settings_path=self.settings_path,
            registry_provider=lambda: (REGISTRY, None),
            sources=self._sources,
            clock=self.clock,
        )
        self._engine, self._scope = engine, scope
        keys = [entry.key for entry in self.options.entries]
        if self.options.epic is not None:
            keys.append(self.options.epic)
        scope.set_keys(keys)
        engine.start()
        self._settle()
        self._feed()

    def stop(self) -> None:
        """Stop the engine (idempotent)."""
        if self._engine is not None:
            self._engine.stop()
            self._engine = None

    def _started_now(self) -> set[str]:
        """Return the sources the engine started at the current fake time."""
        now = self.clock()
        items = self.engine._items  # pylint: disable=protected-access
        return {name for name, item in items.items() if item.last_started == now}

    def _settle(self) -> None:
        """Wait for the publish that holds every poll started at this time."""
        now = self.clock()
        started = self._started_now()
        if not started:
            return

        def settled(snapshot: HubSnapshot) -> bool:
            states = snapshot.sources
            return all(not state.running for state in states.values()) and all(
                name in states and states[name].last_started == now for name in started
            )

        self.recorder.wait(settled)

    def _feed(self) -> None:
        """Step the watch on the latest snapshot; collect its output."""
        if self.exit_code is not None:
            return
        output = self.watch.step(self._seen_snapshot(), self.clock())
        self.out.extend(output.lines)
        self.err.extend(output.errors)
        if output.keys is not None:
            self.key_sets.append(output.keys)
            if self._scope is not None:
                self._scope.set_keys(output.keys)
        self.exit_code = output.exit_code

    def _seen_snapshot(self) -> HubSnapshot | None:
        """Return the latest snapshot, with the frozen list's ``fetched_at``."""
        snapshot = self.recorder.last
        if snapshot is None or self._frozen_list is None:
            return snapshot
        facts = dict(snapshot.global_facts)
        facts[BUILD_LIST] = replace(facts[BUILD_LIST], fetched_at=self._frozen_list)
        return replace(snapshot, global_facts=facts)

    def freeze_list(self) -> None:
        """Keep showing the watch the current listing's ``fetched_at``."""
        assert self.recorder.last is not None
        self._frozen_list = self.recorder.last.global_facts[BUILD_LIST].fetched_at

    def thaw_list(self) -> None:
        """Show the watch the engine's snapshot again."""
        self._frozen_list = None

    def advance(self, delta: timedelta = MINUTE) -> None:
        """Move the clock, tick the engine, wait for the publish, step the watch."""
        self.clock.advance(delta)
        self.engine.tick()
        self._settle()
        self._feed()

    def run(self, max_time: timedelta, step: timedelta = MINUTE) -> int:
        """Advance by ``step`` until the watch ends; fail after ``max_time``.

        Returns:
            The exit code.
        """
        end = self.clock() + max_time
        while self.exit_code is None:
            if self.clock() >= end:
                raise AssertionError(f"no result within {max_time}: {self.lines()}")
            self.advance(step)
        return self.exit_code

    def wait_for(
        self, text: str, max_time: timedelta, step: timedelta = MINUTE
    ) -> None:
        """Advance by ``step`` until a stdout line contains ``text``.

        Fails when the watch ends first or after ``max_time``.
        """
        end = self.clock() + max_time
        while not any(text in line for line in self.out):
            if self.exit_code is not None or self.clock() >= end:
                raise AssertionError(f"no {text!r} within {max_time}: {self.lines()}")
            self.advance(step)

    def lines(self) -> list[str]:
        """Return the stdout lines with the contract's time placeholders."""
        return [normalise(line) for line in self.out]
