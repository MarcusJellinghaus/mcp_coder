"""``rate_limit`` source: copies the GitHub budget record into ``RATE_LIMIT``.

``local`` cost: MW3 keeps the ``x-ratelimit-*`` values of the last GitHub
responses in process memory; this source reads that record and makes no GitHub
call itself.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any, Literal

from mcp_coder.mcp_workspace_github import get_rate_limit_status
from mcp_coder.workflow_utils.rate_budget import COUNTED_RESOURCES, stretch_factor

from ..model import Fact, PartKey
from ..rate_budget import RATE_LIMIT, utc_now
from ..results import SourceResult
from ..settings import Settings
from .base import PollContext

logger = logging.getLogger(__name__)

SOURCE_NAME = "rate_limit"


class RateLimitSource:
    """Copies MW3's in-process budget record into ``RATE_LIMIT``; no network call."""

    name = SOURCE_NAME
    cost: Literal["local"] = "local"
    interval = timedelta(seconds=15)
    after: tuple[str, ...] = ()

    def __init__(self, *, clock: Callable[[], datetime] = utc_now) -> None:
        self._clock = clock
        # A source never runs concurrently with itself, so no lock.
        self._factor: float | None = 1.0

    def enabled(self, settings: Settings) -> bool:
        """Return ``True``; the budget is always shown."""
        del settings
        return True

    def poll(self, ctx: PollContext) -> SourceResult:
        """Read the budget record of ``COUNTED_RESOURCES``.

        ``fetched_at`` is the poll time; the age of the values is the
        ``observed_at`` of each record. A change of the stretch factor is
        logged once.

        Returns:
            ``RATE_LIMIT`` as global fact; ``{}`` before any GitHub response.
        """
        del ctx
        now = self._clock()
        status = get_rate_limit_status()
        kept = {name: status[name] for name in COUNTED_RESOURCES if name in status}
        factor = stretch_factor(kept, now)
        if factor != self._factor:
            if factor is None:
                logger.info("GitHub budget low: polls paused until reset")
            else:
                logger.info("GitHub budget: polls stretched %gx", factor)
            self._factor = factor
        global_facts: dict[PartKey[Any], Fact[Any]] = {RATE_LIMIT: Fact(kept, now)}
        return SourceResult(global_facts=global_facts)
