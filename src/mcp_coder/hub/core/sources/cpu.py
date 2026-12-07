"""``cpu`` source: the machine's CPU load as global fact ``CPU``.

This module is the only caller of ``psutil.cpu_percent`` in the hub. The value
is process-wide: each non-blocking call measures the load since the previous
call, so a second caller would shorten this source's measuring window.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any, Literal

import psutil

from ..model import Fact, PartKey
from ..rate_budget import utc_now
from ..results import SourceResult
from ..settings import Settings
from .base import PollContext

SOURCE_NAME = "cpu"
CPU: PartKey[float] = PartKey("cpu")


def _read_cpu() -> float:
    """Return the CPU load in percent since the previous call."""
    return float(psutil.cpu_percent(interval=None))


class CpuSource:
    """Reads the CPU load every 3 s; the first reading is discarded."""

    name = SOURCE_NAME
    cost: Literal["local"] = "local"
    interval = timedelta(seconds=3)
    after: tuple[str, ...] = ()

    def __init__(
        self,
        *,
        read: Callable[[], float] = _read_cpu,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._read = read
        self._clock = clock
        # A source never runs concurrently with itself, so no lock.
        self._primed = False

    def enabled(self, settings: Settings) -> bool:
        """Return ``True``; the CPU load is always shown."""
        del settings
        return True

    def poll(self, ctx: PollContext) -> SourceResult:
        """Read the CPU load.

        The first ``psutil.cpu_percent(interval=None)`` call has no previous
        call to measure against and always returns ``0.0``.

        Returns:
            ``CPU`` as global fact; nothing on the first poll.
        """
        del ctx
        value = self._read()
        if not self._primed:
            self._primed = True
            return SourceResult()
        global_facts: dict[PartKey[Any], Fact[Any]] = {CPU: Fact(value, self._clock())}
        return SourceResult(global_facts=global_facts)
