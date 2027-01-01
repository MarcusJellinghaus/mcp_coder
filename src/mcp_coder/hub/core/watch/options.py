"""Options of a watch: the mode, its entries and the timers.

Fixed timers are this package's own constants: ``hub/core`` cannot import
``jenkins_tools``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import time, timedelta
from pathlib import Path
from typing import Literal

from ..model import IssueKey
from ..repos import RepoName

Mode = Literal["issue", "issues", "epic", "all"]

IDLE_MINUTES = timedelta(minutes=10)
"""Mode ``issue`` at a ``bots_follow_up`` label: ``your-turn`` after this unchanged."""
JENKINS_ERROR_WINDOW = timedelta(minutes=5)
"""Jenkins failing on every snapshot this long ends the watch (``jenkins-error``).

Epic mode prints ``jenkins-down`` instead and goes on. In the other modes, a build
list that stays old this long is reported once; the watch goes on.
"""
LISTING_FRESH = timedelta(minutes=2)
"""``stuck`` / ``waiting`` only while the build listing is at most this old.

The other modes also hold the follow-up timer and ``idle`` back. Must stay below
the mismatch grace (``GRACE_MINUTES``), so a fresh listing is newer than a label
change that counts as a mismatch.
"""
QUIET_LINE_AFTER = timedelta(minutes=25)
"""Epic mode: a ``still watching`` line after this long without a printed line.

Below the Monitor's 30 min and the follower's 35-min idle limit
(``IDLE_LIMIT_SECONDS`` in ``utils/watch_follow.py``).
"""


@dataclass(frozen=True)
class Entry:
    """One watched issue."""

    name: str
    """As passed; ``""`` in mode ``issue`` (no prefix, no names in results)."""
    key: IssueKey
    """``(RepoRef.full_name, number)``."""


@dataclass(frozen=True)
class WatchOptions:  # pylint: disable=too-many-instance-attributes
    """What a watch watches and its timers."""

    mode: Mode
    entries: tuple[Entry, ...] = ()
    """issue: one; issues: the listed ones; epic: none; all: none."""
    epic: IssueKey | None = None
    repos: frozenset[RepoName] = frozenset()
    """Mode ``all``: the repos with an ``executor_job_path`` at start."""
    idle: timedelta = timedelta(minutes=20)
    stall: timedelta = timedelta(minutes=60)
    report: timedelta = timedelta(minutes=120)
    log_dir: Path = Path(".scratch")
    """Folder of saved build logs; epic mode: the run folder."""
    watch_only: bool = False
    since: float | time | None = None
    """``--since``: minutes back, or a clock time; ``None`` without it."""
