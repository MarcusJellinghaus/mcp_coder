"""Locks and issue cache shared by the Launch interactive cycle and the session row actions.

Every change to the sessions file takes ``SESSIONS_LOCK`` first. Work that holds
both locks always takes ``DETECTION_LOCK`` inside ``SESSIONS_LOCK``, never the
other way round: through ``session_change_locks`` when it detects throughout, or
nested around the re-assessment alone (the reopen in ``actions.sessions``).
"""

from __future__ import annotations

import threading
from collections.abc import Iterator, Sequence
from contextlib import contextmanager

from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.vscodeclaude.types import VSCodeClaudeSession

from .detection_lock import DETECTION_LOCK
from .model import HubSnapshot
from .repos import RepoRegistry

SESSIONS_LOCK = threading.Lock()
"""Process-local: no concurrent writes to the sessions file, no duplicate launch."""

LOCK_POLL = 0.5
"""Seconds per ``SESSIONS_LOCK`` wait before ``stop`` is checked again."""


@contextmanager
def sessions_lock(
    stop: threading.Event | None = None, poll: float = LOCK_POLL
) -> Iterator[bool]:
    """Hold ``SESSIONS_LOCK``.

    Yields ``True`` with the lock held. With ``stop``, the lock is awaited in
    ``poll``-second waits; once ``stop`` is set while waiting, it yields
    ``False`` without taking the lock.

    Args:
        stop: Event that ends the wait; ``None`` waits without a limit.
        poll: Seconds per wait before ``stop`` is checked again.

    Yields:
        Whether ``SESSIONS_LOCK`` is held.
    """
    if stop is None:
        SESSIONS_LOCK.acquire()  # pylint: disable=consider-using-with
    else:
        while not SESSIONS_LOCK.acquire(  # pylint: disable=consider-using-with
            timeout=poll
        ):
            if stop.is_set():
                yield False
                return
    try:
        yield True
    finally:
        SESSIONS_LOCK.release()


@contextmanager
def session_change_locks(
    stop: threading.Event | None = None, poll: float = LOCK_POLL
) -> Iterator[bool]:
    """Hold ``SESSIONS_LOCK`` then ``DETECTION_LOCK`` (always this order).

    Yields ``True`` with both locks held. With ``stop``, ``SESSIONS_LOCK`` is
    awaited as in :func:`sessions_lock`; once ``stop`` is set while waiting,
    it yields ``False`` without taking either lock.

    Args:
        stop: Event that ends the wait for ``SESSIONS_LOCK``; ``None`` waits
            without a limit.
        poll: Seconds per wait before ``stop`` is checked again.

    Yields:
        Whether both locks are held.
    """
    with sessions_lock(stop, poll) as held:
        if not held:
            yield False
            return
        with DETECTION_LOCK:
            yield True


def snapshot_cache(
    snapshot: HubSnapshot,
    registry: RepoRegistry,
    sessions: Sequence[VSCodeClaudeSession],
) -> dict[str, dict[int, IssueData]]:
    """Return G2's ``cached_issues_by_repo`` built from the snapshot.

    Keyed by ``RepoRef.full_name`` for every repo in ``snapshot.repos`` (an
    empty dict when it has no cached issue), plus a ``session["repo"]`` alias
    pointing to the same dict where the sessions file spells a repo
    differently.

    Args:
        snapshot: Snapshot whose ``issues`` fill the cache.
        registry: Configured repos.
        sessions: Sessions whose repo spelling gets an alias key.

    Returns:
        Issues by repo full name, then by issue number.
    """
    cache: dict[str, dict[int, IssueData]] = {
        ref.full_name: {} for ref in registry.refs if ref.name in snapshot.repos
    }
    for (repo, number), issue in snapshot.issues.items():
        cache.setdefault(repo, {})[number] = issue
    for session in sessions:
        ref = registry.by_full_name(session["repo"])
        if (
            ref is not None
            and session["repo"] != ref.full_name
            and ref.full_name in cache
        ):
            cache[session["repo"]] = cache[ref.full_name]
    return cache
