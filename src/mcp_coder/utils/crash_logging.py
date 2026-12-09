"""Crash logging utility using faulthandler.

Provides enable_crash_logging() which enables Python's faulthandler with a
per-process crash log file. This captures native-level tracebacks on crash
(SIGSEGV, SIGABRT, etc.) for post-mortem diagnostics.

At interpreter exit the crash log is deleted when it is empty and kept when it
has content. A hard kill (no atexit handlers run) still leaves an empty file.
"""

import atexit
import contextlib
import faulthandler
import logging
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_state: dict[str, Any] = {"path": None, "handle": None}


def enable_crash_logging(project_dir: Path, command_name: str) -> Path | None:
    """Enable faulthandler with a per-process crash log.

    Creates a log file under ``{project_dir}/logs/faulthandler/`` and enables
    faulthandler to write tracebacks there on fatal signals. The file is
    removed at interpreter exit if it is still empty. The call is
    idempotent — a second call returns the existing path without re-enabling.

    Args:
        project_dir: Project root directory for log storage.
        command_name: CLI command name included in the filename.

    Returns:
        Path to the crash log file, or None if setup failed.
    """
    if _state["path"] is not None:
        path: Path = _state["path"]
        return path

    try:
        log_dir = project_dir / "logs" / "faulthandler"
        os.makedirs(log_dir, exist_ok=True)

        timestamp = datetime.now().isoformat().replace(":", "-").split(".")[0]
        pid = os.getpid()
        filename = f"crash_{command_name}_{timestamp}_{pid}.log"
        crash_path = log_dir / filename

        handle = open(crash_path, "w", encoding="utf-8", buffering=1)  # noqa: SIM115
        _state["handle"] = handle
        _state["path"] = crash_path

        faulthandler.enable(file=handle, all_threads=True)
        atexit.register(_cleanup)
        logger.debug("Crash logging enabled: %s", crash_path)
        return crash_path
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning("Failed to enable crash logging: %s", exc, exc_info=True)
        return None


def _cleanup() -> None:
    """Stop logging to the crash log; delete it if empty; fall back to stderr.

    faulthandler is disabled before the handle is closed, so it never points at
    a closed file, and the handle is closed before the file is deleted, because
    deleting an open file fails on Windows. faulthandler is re-enabled on
    ``sys.__stderr__`` (not ``sys.stderr``, which pytest may replace) so later
    crashes stay visible. No-op when no crash log is open.
    """
    handle = _state["handle"]
    path: Path | None = _state["path"]
    if handle is None:
        return

    faulthandler.disable()
    handle.close()
    with contextlib.suppress(OSError):
        if path is not None and path.stat().st_size == 0:
            path.unlink()
    stderr = sys.__stderr__
    if stderr is not None:
        with contextlib.suppress(Exception):
            faulthandler.enable(file=stderr, all_threads=True)
    _state["handle"] = None
    _state["path"] = None


def _reset_for_testing() -> None:
    """Run the exit cleanup now and drop its atexit registration. Test-only."""
    _cleanup()
    atexit.unregister(_cleanup)
