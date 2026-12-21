"""Shared setting of the watch contract scenarios "Epic (epic)".

Epic #40 of section ``mcp_coder`` with the open sub-issues 43 and 44, entries
named by their number. Import ``fixture_make_harness`` into a test module (as
``fixture_make_harness``) so pytest finds the ``make_harness`` fixture there.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator, Sequence
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any, cast

import pytest

from mcp_coder.hub.core.model import Fact, IssueKey
from mcp_coder.hub.core.results import SourceResult
from mcp_coder.hub.core.watch.options import WatchOptions
from mcp_coder.workflows.pr_health.assess import PrHealth
from tests.hub.builders import make_ref
from tests.hub.core.watch.harness import MCP_CODER, MINUTE, OTHER, WatchHarness

MakeHarness = Callable[..., WatchHarness]

EPIC = (MCP_CODER, 40)
K43 = (MCP_CODER, 43)
K44 = (MCP_CODER, 44)
K12 = (OTHER, 12)

PLANNING = "status-03:planning"
PLAN_REVIEW = "status-04:plan-review"
PLAN_READY = "status-05:plan-ready"
IMPL = "status-06:implementing"
READY_PR = "status-08:ready-pr"
PR_CREATED = "status-10:pr-created"
MERGED = "status-99:merged"
LISTED = "; listed HH:MM:SS"
LONG = timedelta(minutes=30)
STUCK = "(no build running, label is stuck)"
QUIET = "[HH:MM:SS] still watching"

OPEN_PR = PrHealth(43, branch="43-x", branch_status="linked", pr_number=7)
NO_PR = PrHealth(43, branch="43-x", branch_status="linked")


def ts(text: str) -> str:
    """Return ``text`` with the contract's time-stamp placeholder."""
    return f"[HH:MM:SS] {text}"


def event(text: str) -> str:
    """Return the normalised ``EVENT:`` line of ``text``."""
    return ts(f"EVENT: {text}{LISTED}")


def line43(status: str, number: int = 1, step: str = "implement") -> str:
    """Return the build line (without time stamp) of ``mcp_coder - #43``."""
    return f"{status:<8} #{number}  mcp_coder - #43 - {step} - #{number}"


def line44(status: str, number: int = 2, step: str = "implement") -> str:
    """Return the build line (without time stamp) of ``mcp_coder - #44``."""
    return f"{status:<8} #{number}  mcp_coder - #44 - {step} - #{number}"


def saved_name(log_dir: Path, issue: int, number: int) -> str:
    """Return a saved log's normalised path."""
    name = f"jenkins_log_{issue}_implement_{number}"
    return f"{log_dir / name}_<YYYY-MM-DD_HH-MM-SS>.txt"


def set_epic(
    harness: WatchHarness,
    children: Sequence[IssueKey] = (K43, K44),
    *,
    state: str = "open",
    fields: bool = True,
    body: str = "",
) -> None:
    """Put epic #40 into the cache with ``children`` as its ``sub_issues`` refs.

    ``fields=False`` leaves the ``sub_issues`` field out (an old cache);
    ``body`` is the epic's body text.
    """
    harness.cache.set_issue(40, [], state=state)
    epic = cast(dict[str, Any], harness.cache.issues["mcp_coder"][40])
    epic["body"] = body
    if fields:
        epic["sub_issues"] = [make_ref(repo, number) for repo, number in children]


def write_run_toml(harness: WatchHarness, text: str) -> None:
    """Write ``version = 1`` and ``text`` as the run folder's ``run.toml``; bump its mtime.

    The mtime moves at least 1 s past the previous file's, so the reader
    sees every write as a change.
    """
    path = harness.options.log_dir / "run.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    old = path.stat().st_mtime_ns if path.exists() else 0
    path.write_text("version = 1\n" + text, encoding="utf-8")
    mtime = max(path.stat().st_mtime_ns, old + 1_000_000_000)
    os.utime(path, ns=(mtime, mtime))


def set_pr(harness: WatchHarness, health: PrHealth) -> None:
    """Script the PR fact of #43."""
    harness.pr_health.result = SourceResult(facts={K43: Fact(health, harness.clock())})


def run_for(
    harness: WatchHarness, duration: timedelta, step: timedelta = MINUTE
) -> None:
    """Advance by ``step`` for ``duration``; the watch must not end."""
    end = harness.clock() + duration
    while harness.clock() < end:
        harness.advance(step)
        assert harness.exit_code is None, harness.lines()


def wait_count(
    harness: WatchHarness, text: str, count: int, step: timedelta = MINUTE
) -> None:
    """Advance by ``step`` until ``count`` stdout lines contain ``text``."""
    end = harness.clock() + LONG
    while sum(text in line for line in harness.out) < count:
        assert harness.exit_code is None and harness.clock() < end, harness.lines()
        harness.advance(step)


@pytest.fixture(name="make_harness")
def fixture_make_harness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[MakeHarness]:
    """Return a factory of mode-``epic`` harnesses (Launch bot on); stop them after.

    The run folder (``log_dir``) exists, as the CLI creates it before the
    watch starts. After the test, every key set the watch asked for must
    hold the epic.
    """
    made: list[WatchHarness] = []

    def make(**overrides: Any) -> WatchHarness:
        options = WatchOptions(mode="epic", epic=EPIC, log_dir=tmp_path / "logs")
        options = replace(options, **overrides)
        options.log_dir.mkdir(parents=True, exist_ok=True)
        harness = WatchHarness(
            tmp_path,
            monkeypatch,
            options,
            hub_json={"launch": {"bot": True}},
        )
        made.append(harness)
        return harness

    yield make
    for harness in made:
        harness.stop()
        assert all(EPIC in keys for keys in harness.key_sets)
