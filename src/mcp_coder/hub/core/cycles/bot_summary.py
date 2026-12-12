"""The bot run's outcome.

The ``BOT_SUMMARY`` global fact, its log line and the bot logger name.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from ..model import PartKey

LOGGER_NAME = "mcp_coder.hub.bot"

BotKind = Literal["dispatched", "lock_held", "rate_limited", "no_repos", "failed"]


@dataclass(frozen=True)
class BotSummary:
    """Outcome of one bot cycle run.

    Attributes:
        kind: Which path the run took.
        started: Workflow builds started (``dispatched`` only).
        failed: The dispatch stopped fail-fast after an error (``dispatched``).
        stopped: The dispatch was stopped by the stop event (``dispatched``).
        detail: The lock owner (``lock_held``) or the error text (``failed``).
        skipped: ``(repo, config error)`` of every repo this run left out.
        pid: The lock holder's pid (``lock_held``), when known.
        since: Time of the first lock-skipped run in a row (``lock_held``).
        warning: Why the bot dispatches nothing for longer than expected;
            None while nothing is wrong. Set after every run, carry-overs too.
    """

    kind: BotKind
    started: int = 0
    failed: bool = False
    stopped: bool = False
    detail: str = ""
    skipped: tuple[tuple[str, str], ...] = ()
    pid: int | None = None
    since: datetime | None = None
    warning: str | None = None


BOT_SUMMARY: PartKey[BotSummary] = PartKey("bot_summary")


def outcome_line(summary: BotSummary) -> tuple[int, str]:
    """Return the log level and text of a run's outcome.

    The text carries no pid or time, so a lock holder restarting every minute
    does not change it.

    Returns:
        ``(level, text)``: ``started N`` / ``0 started`` (``, failed``,
        ``, stopped``), ``lock held by <owner>``, ``rate limited`` or
        ``no usable repo`` at INFO; ``failed: <detail>`` at WARNING.
    """
    if summary.kind == "lock_held":
        return logging.INFO, f"lock held by {summary.detail}"
    if summary.kind == "rate_limited":
        return logging.INFO, "rate limited"
    if summary.kind == "no_repos":
        return logging.INFO, "no usable repo"
    if summary.kind == "failed":
        return logging.WARNING, f"failed: {summary.detail}"
    text = f"started {summary.started}" if summary.started else "0 started"
    if summary.failed:
        text += ", failed"
    if summary.stopped:
        text += ", stopped"
    return logging.INFO, text
