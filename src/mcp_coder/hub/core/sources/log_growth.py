"""Log growth of running builds: last console lines and since when a log is quiet.

``LogGrowth.update`` reads each running build's console log incrementally
(``get_console_progress``), at most once per ``CHECK_EVERY`` for all builds.
A build not yet tracked is read from offset 0; later checks read from the
stored offset. A size change counts as growth, and so does the first sight of
a build, so after a hub restart a quiet build shows no earlier than
``quiet_after``. Quiet is judged at the last completed check, never at the
caller's poll time: checks slip by up to one poll interval each.

Each read catches its own ``JenkinsError``: offset and tail stay unchanged, one
warning is logged, and a build whose last check failed is never quiet. A
failed read from offset 0 is tried at most ``FIRST_READ_TRIES`` times per build
per hub run; then the build is skipped. Imports only ``jenkins_operations``
and the stdlib, never ``jenkins_tools``.
"""

from __future__ import annotations

import logging
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

from mcp_coder.jenkins_operations.client import JenkinsClient
from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.jenkins_operations.models import BuildInfo

logger = logging.getLogger(__name__)

CHECK_EVERY = timedelta(minutes=5)
"""How often running builds' logs are checked for growth."""
QUIET_AFTER = timedelta(minutes=60)
"""Default time without log growth after which a build counts as quiet."""
TAIL_LINES = 20
"""Console lines kept per build."""
TAIL_WIDTH = 200
"""Characters kept per console line."""
FIRST_READ_TRIES = 2
"""Attempts of the read from offset 0 per build per hub run; then the build is skipped."""

BuildKey = tuple[str, int]
"""(job path, build number)."""


@dataclass(frozen=True)
class LogTail:
    """Last console lines of a running build, and since when its log is quiet."""

    number: int
    lines: tuple[str, ...]
    """Last ``TAIL_LINES`` lines, each cut at ``TAIL_WIDTH`` characters; not scrubbed."""
    quiet_since: datetime | None
    """When the log last grew; set only once the last completed check found no
    growth for ``quiet_after`` and that check did not fail."""


@dataclass
class _Progress:
    """Read state of one build."""

    offset: int
    grown_at: datetime
    lines: deque[str]
    failed: bool = False
    """The last check of this build raised ``JenkinsError``."""


class LogGrowth:
    """Tracks the console log growth of running builds across polls."""

    def __init__(self, quiet_after: timedelta = QUIET_AFTER) -> None:
        self._quiet_after = quiet_after
        # The source never runs concurrently with itself, so no lock.
        self._state: dict[BuildKey, _Progress] = {}
        self._first_failures: dict[BuildKey, int] = {}
        """Failed reads from offset 0 per build not yet in ``_state``."""
        self._next_check: datetime | None = None
        self._last_check: datetime | None = None
        """When the last due check finished; quiet is judged at this time."""

    def update(
        self, client: JenkinsClient, builds: Iterable[BuildInfo], now: datetime
    ) -> dict[BuildKey, LogTail]:
        """Check ``builds`` when a check is due; return the tail of each tracked build.

        Args:
            client: Jenkins client for the console reads.
            builds: The running builds to track; others are dropped.
            now: Current time.

        Returns:
            Per build read successfully at least once and still in ``builds``,
            its tail and ``quiet_since``.
        """
        builds = list(builds)
        keys = {(b.job_path, b.number) for b in builds}
        self._state = {k: p for k, p in self._state.items() if k in keys}
        self._first_failures = {
            k: n for k, n in self._first_failures.items() if k in keys
        }
        if self._next_check is None or now >= self._next_check:
            self._next_check = now + CHECK_EVERY
            for build in builds:
                self._read(client, build, now)
            self._last_check = now
        return {
            key: LogTail(
                key[1],
                tuple(progress.lines),
                progress.grown_at if self._quiet(progress) else None,
            )
            for key, progress in self._state.items()
        }

    def _quiet(self, progress: _Progress) -> bool:
        """Return whether ``progress`` saw no growth for ``quiet_after`` at the last check."""
        if progress.failed or self._last_check is None:
            return False
        return self._last_check - progress.grown_at >= self._quiet_after

    def _read(self, client: JenkinsClient, build: BuildInfo, now: datetime) -> None:
        """Read ``build``'s log from its stored offset and record any growth."""
        key = (build.job_path, build.number)
        progress = self._state.get(key)
        if progress is None and self._first_failures.get(key, 0) >= FIRST_READ_TRIES:
            return
        start = progress.offset if progress is not None else 0
        try:
            text, size, _ = client.get_console_progress(
                build.job_path, build.number, start
            )
        except JenkinsError as exc:
            logger.warning(
                "Console progress of %s #%d failed: %s",
                build.job_path,
                build.number,
                exc,
            )
            if progress is not None:
                progress.failed = True
            else:
                self._first_failures[key] = self._first_failures.get(key, 0) + 1
            return
        if progress is None:
            progress = _Progress(size, now, deque(maxlen=TAIL_LINES))
            self._state[key] = progress
            self._first_failures.pop(key, None)
        elif size != progress.offset:
            progress.offset = size
            progress.grown_at = now
        progress.failed = False
        progress.lines.extend(line[:TAIL_WIDTH] for line in text.splitlines())
