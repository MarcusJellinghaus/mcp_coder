"""Tests for hub.core.sources.jenkins: started builds (``STARTED_BUILDS``)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import cast

from mcp_coder.hub.core.results import SourceResult
from mcp_coder.hub.core.sources.jenkins import STARTED_BUILDS, StartKey
from mcp_coder.jenkins_operations.models import ExecutorSummary
from tests.hub.core.sources.jenkins_fakes import (
    JOB,
    KEY,
    Harness,
    make_build,
    make_ctx,
    make_harness,
    make_ref,
)

IMPLEMENT = (KEY, "implement")
CREATE_PR = (KEY, "create-pr")


def _started(result: SourceResult) -> frozenset[StartKey]:
    value = result.global_facts[STARTED_BUILDS].value
    assert isinstance(value, frozenset)
    return cast(frozenset[StartKey], value)


def _queue(h: Harness, *labels: str) -> None:
    """Script the queue items of the next polls."""
    h.client.summary = ExecutorSummary(0, 4, len(labels), labels)


def test_first_poll_is_baseline(tmp_path: Path) -> None:
    h = make_harness(tmp_path, [make_build(7, status="running")])
    _queue(h, "repo - #5 - create-pr")

    first = h.source.poll(make_ctx())
    second = h.source.poll(make_ctx())

    assert _started(first) == frozenset()
    assert _started(second) == frozenset()


def test_new_queue_item_is_listed(tmp_path: Path) -> None:
    h = make_harness(tmp_path)
    h.source.poll(make_ctx())

    _queue(h, "repo - #5 - implement")
    result = h.source.poll(make_ctx())

    assert _started(result) == {IMPLEMENT}


def test_queue_item_turning_into_running_build_stays_one_pair(
    tmp_path: Path,
) -> None:
    h = make_harness(tmp_path)
    h.source.poll(make_ctx())
    _queue(h, "repo - #5 - implement")
    queued = h.source.poll(make_ctx())

    _queue(h)
    h.client.builds = [make_build(7, status="running")]
    running = h.source.poll(make_ctx())

    assert _started(queued) == {IMPLEMENT}
    assert _started(running) == {IMPLEMENT}


def test_pair_leaves_when_build_ends_and_returns_with_next_build(
    tmp_path: Path,
) -> None:
    h = make_harness(tmp_path)
    h.source.poll(make_ctx())
    h.client.builds = [make_build(7, status="running")]
    running = h.source.poll(make_ctx())

    h.client.builds = [make_build(7)]
    ended = h.source.poll(make_ctx())

    h.client.builds = [make_build(8, status="running", minutes_ago=1), make_build(7)]
    again = h.source.poll(make_ctx())

    assert _started(running) == {IMPLEMENT}
    assert _started(ended) == frozenset()
    assert _started(again) == {IMPLEMENT}


def test_two_steps_of_one_issue_are_both_listed(tmp_path: Path) -> None:
    h = make_harness(tmp_path)
    h.source.poll(make_ctx())

    _queue(h, "repo - #5 - create-pr")
    h.client.builds = [make_build(7, status="running")]
    result = h.source.poll(make_ctx())

    assert _started(result) == {IMPLEMENT, CREATE_PR}


def test_newly_read_job_path_is_baseline_first(tmp_path: Path) -> None:
    two_key = ("owner/two", 9)
    old = make_build(3, status="running", label="two - #9 - plan", job_path="J/Two")
    h = make_harness(tmp_path, [old])
    h.source.poll(make_ctx([make_ref("repo", JOB), make_ref("two", None, 1)]))

    refs = [make_ref("repo", JOB), make_ref("two", "J/Two", 1)]
    joined = h.source.poll(make_ctx(refs))

    new = make_build(
        4,
        status="running",
        label="two - #9 - implement",
        job_path="J/Two",
        minutes_ago=1,
    )
    h.client.builds = [new, old]
    later = h.source.poll(make_ctx(refs))

    assert _started(joined) == frozenset()
    assert _started(later) == {(two_key, "implement")}


def test_unparseable_labels_are_not_listed(tmp_path: Path) -> None:
    h = make_harness(tmp_path)
    h.source.poll(make_ctx())

    _queue(h, "feature-branch-test")
    h.client.builds = [
        make_build(7, status="running", label="feature-branch-test"),
        make_build(8, status="running", label=""),
    ]
    result = h.source.poll(make_ctx())

    assert _started(result) == frozenset()


def test_reconfigured_jenkins_is_baseline(tmp_path: Path) -> None:
    h = make_harness(tmp_path)
    h.source.poll(make_ctx())

    h.factory.client = None
    h.mtime.value = 2.0
    unconfigured = h.source.poll(make_ctx())

    h.client.builds = [make_build(7, status="running")]
    h.factory.client = h.client
    h.mtime.value = 3.0
    restored = h.source.poll(make_ctx())

    assert STARTED_BUILDS not in unconfigured.global_facts
    assert _started(restored) == frozenset()


def test_fetched_at_is_the_poll_time(tmp_path: Path) -> None:
    h = make_harness(tmp_path)
    h.source.poll(make_ctx())

    now = h.clock.advance(timedelta(seconds=10))
    result = h.source.poll(make_ctx())

    assert result.global_facts[STARTED_BUILDS].fetched_at == now
