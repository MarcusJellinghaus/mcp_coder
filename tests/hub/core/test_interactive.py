"""Tests for hub.core.interactive: lock order, stop while waiting, snapshot cache."""

from __future__ import annotations

import threading
from collections.abc import Iterator

import pytest

from mcp_coder.hub.core.detection_lock import DETECTION_LOCK
from mcp_coder.hub.core.interactive import (
    SESSIONS_LOCK,
    session_change_locks,
    sessions_lock,
    snapshot_cache,
)
from mcp_coder.hub.core.model import RepoName, RepoState
from tests.hub.builders import (
    NOW,
    make_issue,
    make_registry,
    make_snapshot,
)
from tests.hub.session_fixtures import make_session


@pytest.fixture(autouse=True)
def _locks_free() -> Iterator[None]:
    """Fail fast when a test leaves either lock held."""
    yield
    assert not SESSIONS_LOCK.locked()
    assert not DETECTION_LOCK.locked()


def _hold_sessions_lock() -> tuple[threading.Thread, threading.Event]:
    """Start a thread holding ``SESSIONS_LOCK`` until the returned event is set."""
    held = threading.Event()
    release = threading.Event()

    def holder() -> None:
        with SESSIONS_LOCK:
            held.set()
            release.wait(5)

    thread = threading.Thread(target=holder, daemon=True)
    thread.start()
    assert held.wait(5)
    return thread, release


def test_session_change_locks_holds_both_inside_and_releases_after() -> None:
    with session_change_locks() as held:
        assert held is True
        assert SESSIONS_LOCK.locked()
        assert DETECTION_LOCK.locked()
    assert not SESSIONS_LOCK.locked()
    assert not DETECTION_LOCK.locked()


def test_waiter_blocks_on_sessions_lock_before_detection_lock() -> None:
    thread, release = _hold_sessions_lock()
    waiting = threading.Event()
    entered = threading.Event()

    def waiter() -> None:
        waiting.set()
        with session_change_locks():
            entered.set()

    waiter_thread = threading.Thread(target=waiter, daemon=True)
    waiter_thread.start()
    assert waiting.wait(5)
    assert not entered.wait(0.05)
    assert not DETECTION_LOCK.locked()

    release.set()
    assert entered.wait(5)
    waiter_thread.join(5)
    thread.join(5)


def test_stop_while_waiting_yields_false_without_any_lock() -> None:
    thread, release = _hold_sessions_lock()
    stop = threading.Event()
    stop.set()
    try:
        with session_change_locks(stop, poll=0.01) as held:
            assert held is False
            assert not DETECTION_LOCK.locked()
    finally:
        release.set()
        thread.join(5)


def test_stop_not_set_yields_true_once_holder_releases() -> None:
    thread, release = _hold_sessions_lock()
    stop = threading.Event()
    result: list[bool] = []
    done = threading.Event()

    def waiter() -> None:
        with session_change_locks(stop, poll=0.01) as held:
            result.append(held)
            result.append(DETECTION_LOCK.locked())
        done.set()

    waiter_thread = threading.Thread(target=waiter, daemon=True)
    waiter_thread.start()
    assert not done.wait(0.05)
    release.set()
    assert done.wait(5)
    waiter_thread.join(5)
    thread.join(5)
    assert result == [True, True]


def test_sessions_lock_holds_only_the_sessions_lock() -> None:
    with sessions_lock() as held:
        assert held is True
        assert SESSIONS_LOCK.locked()
        assert not DETECTION_LOCK.locked()
    assert not SESSIONS_LOCK.locked()


def test_sessions_lock_yields_false_once_stop_is_set_while_held_elsewhere() -> None:
    thread, release = _hold_sessions_lock()
    stop = threading.Event()
    result: list[bool] = []
    done = threading.Event()

    def waiter() -> None:
        with sessions_lock(stop, poll=0.01) as held:
            result.append(held)
        done.set()

    waiter_thread = threading.Thread(target=waiter, daemon=True)
    try:
        waiter_thread.start()
        assert not done.wait(0.05)
        stop.set()
        assert done.wait(5)
        assert result == [False]
        assert SESSIONS_LOCK.locked()  # still the holder's
    finally:
        release.set()
        waiter_thread.join(5)
        thread.join(5)


def _repos(*names: str) -> dict[RepoName, RepoState]:
    return {RepoName(name): RepoState(last_fetched=NOW) for name in names}


def test_snapshot_cache_keys_are_full_names_filled_from_issues() -> None:
    registry = make_registry("a", "b")
    issue1 = make_issue(1, repo="owner/a")
    issue2 = make_issue(2, repo="owner/b")
    snapshot = make_snapshot(
        issues={("owner/a", 1): issue1, ("owner/b", 2): issue2},
        repos=_repos("a", "b"),
    )

    cache = snapshot_cache(snapshot, registry, [])

    assert cache == {"owner/a": {1: issue1}, "owner/b": {2: issue2}}


def test_snapshot_cache_shown_repo_without_issues_gets_empty_dict() -> None:
    registry = make_registry("a", "b")
    snapshot = make_snapshot(issues={}, repos=_repos("a"))

    assert snapshot_cache(snapshot, registry, []) == {"owner/a": {}}


def test_snapshot_cache_alias_for_differently_spelled_session_repo() -> None:
    registry = make_registry("repo")
    issue = make_issue(1)
    snapshot = make_snapshot(issues={("owner/repo", 1): issue}, repos=_repos("repo"))

    cache = snapshot_cache(snapshot, registry, [make_session(1, repo="Owner/Repo")])

    assert cache["Owner/Repo"] is cache["owner/repo"]
    assert cache["Owner/Repo"] == {1: issue}


def test_snapshot_cache_session_of_unconfigured_repo_adds_nothing() -> None:
    registry = make_registry("repo")
    snapshot = make_snapshot(issues={}, repos=_repos("repo"))

    cache = snapshot_cache(snapshot, registry, [make_session(1, repo="other/x")])

    assert cache == {"owner/repo": {}}
