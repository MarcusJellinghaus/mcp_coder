"""Single-instance lock of the hub: one ``hub.lock`` per user (D-29).

The lock file is never deleted; the OS lock dies with the process, so a
killed hub leaves no stale lock.
"""

from __future__ import annotations

from contextlib import ExitStack
from pathlib import Path

from mcp_coder.mcp_workspace import FileLockTimeout, file_lock
from mcp_coder.utils.user_app_data import get_user_app_data_dir

__all__ = ["FileLockTimeout", "default_lock_path", "hold_instance_lock"]


def default_lock_path() -> Path:
    """Return the user's hub lock file (``<app data>/hub.lock``)."""
    return get_user_app_data_dir("mcp_coder") / "hub.lock"


def hold_instance_lock(stack: ExitStack, path: Path) -> None:
    """Take the lock on ``path`` without waiting; ``stack`` releases it on close.

    ``FileLockTimeout`` propagates when another hub (or another holder in this
    process) holds the lock.
    """
    stack.enter_context(file_lock(path, timeout=0))
