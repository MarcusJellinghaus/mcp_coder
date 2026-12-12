"""Log a repeated warning of the ``sessions`` or bot path once, not every run.

The ``sessions`` source runs every 10 s; G2 helpers log some WARNINGs on every
run (e.g. an open issue without a status label). The bot cycle runs the
coordinator path every minute, which repeats the same WARNINGs (untrusted issue
bodies skipped, multiple status labels, untrusted PR feedback). A logger-level
filter only sees records created by that logger, so the filter is installed on
each module logger of these paths by name. The vscodeclaude ``issue_cache`` and
``issues`` loggers of the ``issue_cache`` path are not covered: their warnings
(e.g. a repo's cache build failing) must show again each time they recur.

Trade-off: the filter sits on the whole ``mcp_coder.workflows.coordinator.cycle``
logger, so recurring ERRORs there (e.g. "Failed processing issue #N: ...",
"Cache failed for ... using direct fetch") show only once per hub run (same
logger and rendered message). A logger-level filter can't tell those apart from
the every-minute untrusted-body and multiple-status-label messages. Nothing goes
unreported: a dispatch failure still produces the hub's own cycle-level
``failed=True`` line on ``mcp_coder.hub.bot`` and the footer summary on every
cycle; a cache failure falls back to a direct fetch, so the cycle still
dispatches. Only the coordinator's own detail text is shown once.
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

BOT_PATH_LOGGERS: tuple[str, ...] = (
    # Untrusted-body skips, multiple status labels.
    "mcp_coder.workflows.coordinator.cycle",
    # Untrusted PR feedback.
    "mcp_coder.workflows.pr_health.checks",
)

WARN_ONCE_LOGGERS: tuple[str, ...] = SESSION_PATH_LOGGERS + BOT_PATH_LOGGERS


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


def install(names: Sequence[str] = WARN_ONCE_LOGGERS) -> WarnOnceFilter:
    """Add one new ``WarnOnceFilter`` to every named logger.

    Returns:
        The installed filter, for ``remove``.
    """
    filt = WarnOnceFilter()
    for name in names:
        logging.getLogger(name).addFilter(filt)
    return filt


def remove(filt: WarnOnceFilter, names: Sequence[str] = WARN_ONCE_LOGGERS) -> None:
    """Remove the filter from every named logger (a missing one is ignored)."""
    for name in names:
        logging.getLogger(name).removeFilter(filt)
