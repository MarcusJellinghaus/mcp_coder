"""Options of the watcher and its --list line.

Holds Options and the --list line list_line() (its summary, describe(), lives
in jenkins_operations.builds). The --output copy of stdout lives in
mcp_coder.utils.tee_output; tools/jenkins_watch_follow.py reads that file and
prints its event lines.
"""

import re
from dataclasses import dataclass
from datetime import time as clock_time
from pathlib import Path

from mcp_coder.jenkins_operations import BuildInfo
from mcp_coder.jenkins_operations.builds import (
    describe as describe,  # explicit re-export: watch.py imports it from here
)


@dataclass(frozen=True)
class Options:
    """What to watch and for how long. Interval in seconds, the others in minutes."""

    job: str | None
    pattern: re.Pattern[str] | None
    limit: int
    interval: float
    idle: float
    stall: float
    report: float
    log_dir: Path
    watch_only: bool = False
    issue: int | None = None
    # --since: minutes back, or a local clock time; None skips the look-back.
    since: float | clock_time | None = None
    # --repo: the [coordinator.repos.*] section; the --issue entry's display-name prefix.
    repo: str | None = None


def list_line(build: BuildInfo) -> str:
    """Return a build's line for --list: start time, duration, summary.

    Args:
        build: The build

    Returns:
        The line
    """
    started = build.timestamp.astimezone()
    duration = f"{build.duration_ms / 60_000:.0f} min" if build.duration_ms else ""
    return f"{started:%Y-%m-%d %H:%M}  {duration:>7}  {describe(build)}"
