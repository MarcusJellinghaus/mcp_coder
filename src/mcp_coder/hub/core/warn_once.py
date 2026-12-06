"""Log a repeated G2 warning of the ``sessions`` path once, not every poll.

The ``sessions`` source runs every 10 s; G2 helpers log some WARNINGs on every
run (e.g. an open issue without a status label). A logger-level filter only
sees records created by that logger, so the filter is installed on each module
logger of the path by name. The ``cycle`` and ``issues`` loggers of the
``issue_cache`` path are not covered: their warnings (e.g. a repo's cache
build failing) must show again each time they recur.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Sequence

SESSION_PATH_LOGGERS: tuple[str, ...] = (
    "mcp_coder.workflows.vscodeclaude.status",
    "mcp_coder.workflows.vscodeclaude.helpers",
    "mcp_coder.workflows.vscodeclaude.detection",
    "mcp_coder.workflows.vscodeclaude.assessment",
)


class WarnOnceFilter(logging.Filter):
    """Pass a WARNING (or higher) once per logger name and rendered message."""

    def __init__(self) -> None:
        super().__init__()
        self._lock = threading.Lock()
        self._seen: set[tuple[str, str]] = set()

    def filter(self, record: logging.LogRecord) -> bool:
        """Return ``False`` for a WARNING+ record already passed; else ``True``."""
        if record.levelno < logging.WARNING:
            return True
        key = (record.name, record.getMessage())
        with self._lock:
            if key in self._seen:
                return False
            self._seen.add(key)
        return True


def install(names: Sequence[str] = SESSION_PATH_LOGGERS) -> WarnOnceFilter:
    """Add one new ``WarnOnceFilter`` to every named logger.

    Returns:
        The installed filter, for ``remove``.
    """
    filt = WarnOnceFilter()
    for name in names:
        logging.getLogger(name).addFilter(filt)
    return filt


def remove(filt: WarnOnceFilter, names: Sequence[str] = SESSION_PATH_LOGGERS) -> None:
    """Remove the filter from every named logger (a missing one is ignored)."""
    for name in names:
        logging.getLogger(name).removeFilter(filt)
