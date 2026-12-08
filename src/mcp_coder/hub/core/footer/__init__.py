"""Registered footer segments (``SEGMENTS``); types live in ``base``."""

from __future__ import annotations

from .base import FooterSegment
from .basic import ENGINE_STATE, LAST_FETCH
from .filters import FILTERS_ACTIVE_SEGMENT
from .jenkins import CPU_SEGMENT, EXECUTORS_SEGMENT
from .launch_bot import LAUNCH_BOT_SEGMENT
from .rate_limit import RATE_LIMIT_SEGMENT
from .sessions import SESSIONS_SEGMENT

SEGMENTS: list[FooterSegment] = [
    LAST_FETCH,
    ENGINE_STATE,
    RATE_LIMIT_SEGMENT,
    SESSIONS_SEGMENT,
    LAUNCH_BOT_SEGMENT,
    EXECUTORS_SEGMENT,
    CPU_SEGMENT,
    FILTERS_ACTIVE_SEGMENT,
]
