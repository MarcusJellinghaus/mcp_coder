"""Tests for hub.core.sources.jenkins: finished builds, log label, pending label."""

from __future__ import annotations

import dataclasses
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import cast

import pytest

from mcp_coder.hub.core.memory import BuildExcerpt, PendingLabel, RowMemory
from mcp_coder.hub.core.results import SourceResult
from mcp_coder.hub.core.sources.jenkins import (
    FINISHED_BUILDS,
    KEEP_FINISHED,
    FinishedBuild,
    excerpt_update,
    pending_update,
)
from mcp_coder.jenkins_operations.builds import build_end
from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.utils.log_utils import REDACTED_VALUE
from tests.hub.builders import NOW
from tests.hub.core.sources.jenkins_fakes import (
    JOB,
    KEY,
    NEW_LABEL,
    Harness,
    make_build,
    make_ctx,
    make_harness,
    make_ref,
)

PLAIN_LOG = "Started by user\nFinished: SUCCESS\n"
FAIL_LOG = "Started by user\nERROR: push failed token=abc123\nFinished: FAILURE\n"
FAIL_LABEL_LOG = (
    "Started by user\n"
    "Successfully updated issue #5 label: status-06:implementing → "
    f"{NEW_LABEL}\n"
    "ERROR: push failed token=abc123\n"
    "Finished: FAILURE\n"
)


def _end(build: BuildInfo) -> datetime:
    end = build_end(build)
    assert end is not None
    return end


def _finished(result: SourceResult) -> tuple[FinishedBuild, ...]:
    value = result.global_facts[FINISHED_BUILDS].value
    assert isinstance(value, tuple)
    return cast(tuple[FinishedBuild, ...], value)


def _pending(build: BuildInfo, label: str = NEW_LABEL) -> PendingLabel:
    return PendingLabel(label, (build.job_path, build.number), _end(build))


def _finish_one(h: Harness) -> tuple[BuildInfo, SourceResult]:
    """Poll build 7 running, then finished; return it and the second result."""
    h.client.builds = [make_build(7, status="running")]
    h.source.poll(make_ctx())
    done = make_build(7)
    h.client.builds = [done]
    return done, h.source.poll(make_ctx())


def _finish_with_log(
    h: Harness, status: str, log: str = FAIL_LOG, number: int = 7
) -> tuple[BuildInfo, SourceResult]:
    """Poll build ``number`` running, then ended ``status`` with console ``log``."""
    h.client.logs[(JOB, number)] = log
    running = make_build(number, status="running")
    h.client.builds = [running, *(b for b in h.client.builds if b.number != number)]
    h.source.poll(make_ctx())
    done = make_build(number, status=status)
    h.client.builds = [done, *(b for b in h.client.builds if b.number != number)]
    return done, h.source.poll(make_ctx())


def test_first_poll_is_baseline(tmp_path: Path) -> None:
    h = make_harness(tmp_path, [make_build(7), make_build(6, minutes_ago=30)])

    result = h.source.poll(make_ctx())

    assert not h.client.downloads
    assert _finished(result) == ()
    assert result.memory[KEY](RowMemory()).pending_label is None
    assert h.cache.calls == 0


def test_running_to_success_downloads_and_sets_pending_label(tmp_path: Path) -> None:
    h = make_harness(tmp_path)

    done, result = _finish_one(h)

    assert h.client.downloads == [(JOB, 7)]
    assert _finished(result) == (FinishedBuild(KEY, done, NEW_LABEL),)
    assert result.global_facts[FINISHED_BUILDS].fetched_at == NOW
    assert result.memory[KEY](RowMemory()) == RowMemory(
        last_build=done, pending_label=_pending(done)
    )


def test_build_appearing_already_finished_is_a_transition(tmp_path: Path) -> None:
    h = make_harness(tmp_path)
    h.source.poll(make_ctx())

    done = make_build(8)
    h.client.builds = [done]
    result = h.source.poll(make_ctx())

    assert h.client.downloads == [(JOB, 8)]
    assert _finished(result) == (FinishedBuild(KEY, done, NEW_LABEL),)


def test_unknown_status_is_not_finished(tmp_path: Path) -> None:
    h = make_harness(tmp_path, [make_build(7, status="running")])
    h.source.poll(make_ctx())

    h.client.builds = [make_build(7, status="unknown")]
    result = h.source.poll(make_ctx())

    assert not h.client.downloads
    assert _finished(result) == ()
    assert result.memory[KEY](RowMemory()).pending_label is None


def test_third_poll_does_not_download_again(tmp_path: Path) -> None:
    h = make_harness(tmp_path)
    done, second = _finish_one(h)
    remembered = second.memory[KEY](RowMemory())

    third = h.source.poll(make_ctx())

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
    done = make_build(7)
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
    done = make_build(7)
    new = FinishedBuild(KEY, done, NEW_LABEL)

    kept = pending_update(new, last_fetched=None)(RowMemory())
    read = pending_update(new, last_fetched=_end(done) + timedelta(seconds=1))(
        RowMemory()
    )

    assert kept.pending_label == _pending(done)
    assert read.pending_label is None


def test_snapshot_last_fetched_clears_overlay_and_drops_key(tmp_path: Path) -> None:
    # pylint: disable=protected-access
    h = make_harness(tmp_path)
    done, second = _finish_one(h)
    remembered = second.memory[KEY](RowMemory())
    assert h.source._overlays == {KEY: _end(done)}

    older = h.source.poll(make_ctx(last_fetched={"repo": _end(done)}))
    assert older.memory[KEY](remembered) == remembered
    assert KEY in h.source._overlays

    newer = h.source.poll(
        make_ctx(last_fetched={"repo": _end(done) + timedelta(seconds=1)})
    )
    assert newer.memory[KEY](remembered).pending_label is None
    assert KEY not in h.source._overlays


def test_newer_build_without_label_change_clears_older_overlay(
    tmp_path: Path,
) -> None:
    # pylint: disable=protected-access
    h = make_harness(tmp_path)
    done, second = _finish_one(h)
    remembered = second.memory[KEY](RowMemory())

    newer = make_build(8, minutes_ago=2)
    h.client.logs[(JOB, 8)] = PLAIN_LOG
    h.client.builds = [newer, done]
    read_at = _end(newer) + timedelta(seconds=1)
    result = h.source.poll(make_ctx(last_fetched={"repo": read_at}))

    assert _finished(result)[-1] == FinishedBuild(KEY, newer, None)
    updated = result.memory[KEY](remembered)
    assert updated.pending_label is None
    assert updated.last_build == newer
    assert KEY not in h.source._overlays


def test_overlay_cleared_after_entry_aged_out(tmp_path: Path) -> None:
    # pylint: disable=protected-access
    h = make_harness(tmp_path)
    done, second = _finish_one(h)
    remembered = second.memory[KEY](RowMemory())

    h.clock.advance(KEEP_FINISHED + timedelta(hours=1))
    aged = h.source.poll(make_ctx())
    assert _finished(aged) == ()
    assert KEY in h.source._overlays
    assert aged.memory[KEY](remembered) == remembered

    cleared = h.source.poll(
        make_ctx(last_fetched={"repo": _end(done) + timedelta(minutes=5)})
    )
    assert cleared.memory[KEY](remembered).pending_label is None
    assert KEY not in h.source._overlays


def test_builds_ended_before_cutoff_after_outage_are_skipped(tmp_path: Path) -> None:
    # pylint: disable=protected-access
    h = make_harness(
        tmp_path, [make_build(7, status="running"), make_build(8, status="running")]
    )
    h.source.poll(make_ctx())

    h.clock.advance(KEEP_FINISHED + timedelta(hours=1))
    old = make_build(7)
    recent = dataclasses.replace(
        make_build(8), timestamp=h.clock() - timedelta(minutes=5)
    )
    h.client.builds = [recent, old]
    result = h.source.poll(make_ctx())

    assert h.client.downloads == [(JOB, 8)]
    assert _finished(result) == (FinishedBuild(KEY, recent, NEW_LABEL),)
    assert h.source._overlays == {KEY: _end(recent)}
    assert result.memory[KEY](RowMemory()).pending_label == _pending(recent)


def test_job_path_joining_later_is_baseline_first(tmp_path: Path) -> None:
    two_key = ("owner/two", 9)
    old = make_build(3, label="two - #9 - plan", job_path="J/Two")
    h = make_harness(tmp_path, [old])
    h.source.poll(make_ctx([make_ref("repo", JOB), make_ref("two", None, 1)]))

    refs = [make_ref("repo", JOB), make_ref("two", "J/Two", 1)]
    joined = h.source.poll(make_ctx(refs))

    assert not h.client.downloads
    assert _finished(joined) == ()
    assert joined.memory[two_key](RowMemory()).pending_label is None

    done = make_build(4, label="two - #9 - plan", job_path="J/Two", minutes_ago=1)
    h.client.builds = [done, old]
    result = h.source.poll(make_ctx(refs))

    assert h.client.downloads == [("J/Two", 4)]
    assert _finished(result) == (FinishedBuild(two_key, done, NEW_LABEL),)
    assert result.memory[two_key](RowMemory()).pending_label == _pending(done)


def test_credentials_removed_then_restored(tmp_path: Path) -> None:
    # pylint: disable=protected-access
    h = make_harness(tmp_path)
    done, second = _finish_one(h)
    remembered = second.memory[KEY](RowMemory())

    h.factory.client = None
    h.mtime.value = 2.0
    unread = h.source.poll(make_ctx())
    assert FINISHED_BUILDS not in unread.global_facts
    assert set(unread.memory) == {KEY}
    assert unread.memory[KEY](remembered) == remembered
    assert KEY in h.source._overlays

    read = h.source.poll(
        make_ctx(last_fetched={"repo": _end(done) + timedelta(seconds=1)})
    )
    assert read.memory[KEY](remembered).pending_label is None
    assert KEY not in h.source._overlays

    meanwhile = make_build(8, minutes_ago=2)
    h.client.builds = [meanwhile, done]
    h.factory.client = h.client
    h.mtime.value = 3.0
    restored = h.source.poll(make_ctx())

    assert h.client.downloads == [(JOB, 7)]
    assert all(f.build != meanwhile for f in _finished(restored))
    assert restored.memory[KEY](RowMemory()).pending_label is None


def test_download_error_logs_warning_and_sets_no_label(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # pylint: disable=protected-access
    h = make_harness(tmp_path)
    h.client.logs[(JOB, 7)] = JenkinsError("404 Not Found")

    with caplog.at_level(logging.WARNING, logger="mcp_coder.hub.core.sources.jenkins"):
        done, result = _finish_one(h)

    assert _finished(result) == (FinishedBuild(KEY, done, None),)
    assert result.memory[KEY](RowMemory()).pending_label is None
    assert not h.source._overlays
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert warnings == [f"Console log of {JOB} #7 unavailable: 404 Not Found"]


def test_entry_dropped_two_hours_after_build_end(tmp_path: Path) -> None:
    h = make_harness(tmp_path)
    done, _ = _finish_one(h)
    end = _end(done)

    h.clock.advance(end + KEEP_FINISHED - NOW)
    assert _finished(h.source.poll(make_ctx())) == (
        FinishedBuild(KEY, done, NEW_LABEL),
    )

    h.clock.advance(timedelta(seconds=1))
    assert _finished(h.source.poll(make_ctx())) == ()


def test_log_cache_opened_once_across_polls(tmp_path: Path) -> None:
    h = make_harness(
        tmp_path,
        [
            make_build(7, status="running"),
            make_build(8, status="running", minutes_ago=5),
        ],
    )
    h.source.poll(make_ctx())
    h.client.builds = [make_build(7), make_build(8, status="running", minutes_ago=5)]
    h.source.poll(make_ctx())
    h.client.builds = [make_build(7), make_build(8, minutes_ago=5)]
    h.source.poll(make_ctx())

    assert h.client.downloads == [(JOB, 7), (JOB, 8)]
    assert h.cache.calls == 1


@pytest.mark.parametrize("status", ["failure", "unstable", "aborted"])
def test_problem_build_stores_excerpt(tmp_path: Path, status: str) -> None:
    h = make_harness(tmp_path)

    _, result = _finish_with_log(h, status)

    (finished,) = _finished(result)
    assert finished.excerpt is not None
    assert finished.excerpt.total == len(finished.excerpt.matches) == 2
    memory = result.memory[KEY](RowMemory())
    assert memory.build_excerpt == BuildExcerpt((JOB, 7), finished.excerpt)


def test_excerpt_lines_are_scrubbed(tmp_path: Path) -> None:
    h = make_harness(tmp_path)

    _, result = _finish_with_log(h, "failure")

    excerpt = _finished(result)[0].excerpt
    assert excerpt is not None
    first = excerpt.matches[0]
    assert first.kind == "error"
    assert REDACTED_VALUE in first.text
    assert "abc123" not in first.text


@pytest.mark.parametrize("prefix", ["ghp_", "github_pat_"])
def test_token_across_the_warning_cut_is_scrubbed(tmp_path: Path, prefix: str) -> None:
    body = "Zq9" * 12
    # The 200-character cut leaves the prefix and 9 body characters: too few
    # for the token pattern, so only scrubbing the whole line redacts it.
    warning = "WARNING: " + "x" * (181 - len(prefix)) + " " + prefix + body
    assert len(warning[: warning.index(prefix)]) + len(prefix) + 9 == 200
    h = make_harness(tmp_path)

    _, result = _finish_with_log(
        h, "unstable", f"Started by user\n{warning}\nFinished: UNSTABLE\n"
    )

    excerpt = _finished(result)[0].excerpt
    assert excerpt is not None
    (shown,) = [m for m in excerpt.matches if m.kind == "warning"]
    assert prefix not in shown.text
    assert "Zq9" not in shown.text
    assert REDACTED_VALUE in shown.text


def test_success_build_stores_no_excerpt(tmp_path: Path) -> None:
    h = make_harness(tmp_path)

    _, result = _finish_with_log(h, "success")

    assert _finished(result)[0].excerpt is None
    assert result.memory[KEY](RowMemory()).build_excerpt is None


def test_failure_with_label_change_composes_all_updates(tmp_path: Path) -> None:
    h = make_harness(tmp_path)

    done, result = _finish_with_log(h, "failure", FAIL_LABEL_LOG)

    memory = result.memory[KEY](RowMemory())
    assert memory.pending_label == _pending(done)
    assert memory.last_build == done
    assert memory.build_excerpt is not None
    assert memory.build_excerpt.build == (JOB, 7)


def test_excerpt_survives_after_entry_aged_out(tmp_path: Path) -> None:
    h = make_harness(tmp_path)
    _, result = _finish_with_log(h, "failure")
    remembered = result.memory[KEY](RowMemory())
    assert remembered.build_excerpt is not None

    h.clock.advance(KEEP_FINISHED + timedelta(hours=1))
    aged = h.source.poll(make_ctx())

    assert _finished(aged) == ()
    assert aged.memory[KEY](remembered).build_excerpt == remembered.build_excerpt


def test_newer_failure_build_replaces_excerpt(tmp_path: Path) -> None:
    h = make_harness(tmp_path)
    _, first = _finish_with_log(h, "failure")
    remembered = first.memory[KEY](RowMemory())

    _, second = _finish_with_log(h, "failure", number=8)

    updated = second.memory[KEY](remembered)
    assert updated.build_excerpt is not None
    assert updated.build_excerpt.build == (JOB, 8)


def test_download_error_stores_no_excerpt(tmp_path: Path) -> None:
    h = make_harness(tmp_path)
    h.client.logs[(JOB, 7)] = JenkinsError("404 Not Found")
    h.client.builds = [make_build(7, status="running")]
    h.source.poll(make_ctx())

    h.client.builds = [make_build(7, status="failure")]
    result = h.source.poll(make_ctx())

    assert _finished(result)[0].excerpt is None
    assert result.memory[KEY](RowMemory()).build_excerpt is None


def test_excerpt_update_is_identity_without_excerpt() -> None:
    memory = RowMemory(refreshed_at=NOW)
    done = make_build(7)

    assert excerpt_update(None)(memory) == memory
    assert excerpt_update(FinishedBuild(KEY, done, None))(memory) == memory
