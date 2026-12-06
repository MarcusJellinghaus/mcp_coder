"""Dispatch lock shared by ``mcp-coder coordinator`` and the hub.

Every dispatch cycle holds ``~/.mcp_coder/coordinator_dispatch.lock`` so two
cycles never dispatch at the same time. The lock is taken without waiting: a
cycle that cannot get it is skipped, not queued.

The lock is an OS file lock, so the OS releases it when the holding process
dies. There is no PID- or age-based takeover: a held lock always means a live
holder. While held, the file starts with one JSON line naming the holder
(owner, PID, start time). That line is informational only — it is shown to a
skipped cycle and never decides who holds the lock. It is cleared before the
lock is released.
"""

import contextlib
import json
import os
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import BinaryIO, NamedTuple

from ...mcp_workspace import FileLockTimeout, file_lock
from ...utils.user_app_data import get_user_app_data_dir

LOCK_FILE_NAME = "coordinator_dispatch.lock"


class LockHolder(NamedTuple):
    """Holder info read from the lock file."""

    owner: str  # "coordinator" or "hub"
    pid: int
    started: str  # ISO timestamp, local time with offset, seconds precision


class LockState(NamedTuple):
    """Outcome of trying to take the dispatch lock."""

    acquired: bool
    # Set only when not acquired; None means the holder is unknown.
    holder: LockHolder | None


class DispatchLockError(Exception):
    """The dispatch lock file could not be opened or written."""


def dispatch_lock_path() -> Path:
    """Return the path of the dispatch lock file."""
    return get_user_app_data_dir("mcp_coder") / LOCK_FILE_NAME


def read_lock_holder(path: Path) -> LockHolder | None:
    """Read the holder line at the start of the lock file.

    Args:
        path: The lock file.

    Returns:
        The holder, or None when the file is missing, empty or unreadable.
    """
    try:
        with open(path, "rb") as handle:
            line = handle.readline()
        data = json.loads(line.decode("utf-8"))
        return LockHolder(str(data["owner"]), int(data["pid"]), str(data["started"]))
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _write_holder(handle: BinaryIO, owner: str) -> None:
    """Write the holder line at the start of the open lock file.

    Truncates after the line so a longer line left by a killed holder is gone.
    """
    record = {
        "owner": owner,
        "pid": os.getpid(),
        "started": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    handle.seek(0)
    handle.write((json.dumps(record) + "\n").encode("utf-8"))
    handle.truncate()
    handle.flush()


@contextlib.contextmanager
def dispatch_lock(path: Path, owner: str) -> Iterator[LockState]:
    """Try to take the dispatch lock without waiting.

    Only the acquire and the holder write are guarded: exceptions raised in
    the caller's ``with`` body propagate unchanged.

    Args:
        path: The lock file (see ``dispatch_lock_path``).
        owner: Name written to the holder line, e.g. ``"coordinator"``.

    Yields:
        ``LockState(True, None)`` when acquired; ``LockState(False, holder)``
        when another cycle holds the lock.

    Raises:
        DispatchLockError: The lock file could not be opened or written.
    """
    with contextlib.ExitStack() as stack:
        handle: BinaryIO | None = None
        try:
            handle = stack.enter_context(file_lock(path, timeout=0))
            _write_holder(handle, owner)
        except FileLockTimeout:
            pass  # held by another cycle
        except OSError as exc:
            raise DispatchLockError(
                f"Cannot use dispatch lock file {path}: {exc}"
            ) from exc
        if handle is None:
            yield LockState(False, read_lock_holder(path))
            return
        try:
            yield LockState(True, None)
        finally:
            # Cleared while still locked, so a skipped cycle never reads the
            # line of a holder that has already released.
            handle.truncate(0)
