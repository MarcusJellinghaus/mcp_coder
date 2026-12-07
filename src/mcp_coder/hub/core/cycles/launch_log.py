"""Launch log: one INFO line per launch outcome, ``skipped`` only on change."""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence

from mcp_coder.workflows.vscodeclaude.types import LaunchOutcome

LOGGER_NAME = "mcp_coder.hub.launch"
logger = logging.getLogger(LOGGER_NAME)

_DIGITS = re.compile(r"\d+")


def format_outcome(outcome: LaunchOutcome) -> str:
    """Return ``<repo>[#<n>] <kind>[: reason]``; ``issue=None`` → no ``#<n>``."""
    text = outcome.repo
    if outcome.issue is not None:
        text += f"#{outcome.issue}"
    text += f" {outcome.kind}"
    if outcome.reason:
        text += f": {outcome.reason}"
    return text


def _skip_key(outcome: LaunchOutcome) -> tuple[str, int | None, str]:
    """Return the change key of a ``skipped`` outcome.

    Repo-level outcomes (``issue=None``) are capacity skips; their digits are
    dropped so a changed session count alone does not log again.
    """
    reason = outcome.reason
    if outcome.issue is None:
        reason = _DIGITS.sub("N", reason)
    return (outcome.repo, outcome.issue, reason)


class LaunchLog:
    """Logs launch outcomes; a ``skipped`` outcome only when it changed vs. the previous call."""

    def __init__(self) -> None:
        self._last_skipped: frozenset[tuple[str, int | None, str]] = frozenset()

    def emit(self, outcomes: Sequence[LaunchOutcome], *, partial: bool = False) -> None:
        """Log one INFO line per outcome; repeated ``skipped`` outcomes are left out.

        Args:
            outcomes: The outcomes of one cycle run.
            partial: The run ended early (e.g. a rate limit), so skips it did
                not reach are kept in the memory instead of being forgotten.
        """
        seen: set[tuple[str, int | None, str]] = set()
        for outcome in outcomes:
            if outcome.kind == "skipped":
                key = _skip_key(outcome)
                seen.add(key)
                if key in self._last_skipped:
                    continue
            logger.info("%s", format_outcome(outcome))
        if partial:
            self._last_skipped |= seen
        else:
            self._last_skipped = frozenset(seen)
