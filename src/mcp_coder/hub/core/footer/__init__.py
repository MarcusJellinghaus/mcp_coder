"""Registered footer segments (``SEGMENTS``); types live in ``base``."""

from __future__ import annotations

from .base import FooterSegment
from .basic import ENGINE_STATE, KEPT_MERGED_SEGMENT, LAST_FETCH, SETTINGS_NOTICE
from .filters import FILTERS_ACTIVE_SEGMENT, HIDDEN_BY_SHOW_SEGMENT
from .jenkins import AGENTS_OFFLINE_SEGMENT, CPU_SEGMENT, EXECUTORS_SEGMENT
from .launch_bot import LAUNCH_BOT_SEGMENT
from .rate_limit import RATE_LIMIT_SEGMENT
from .repo_alerts import REPO_ALERTS_SEGMENT
from .sessions import SESSIONS_SEGMENT

SEGMENTS: list[FooterSegment] = [
    LAST_FETCH,
    ENGINE_STATE,
    SETTINGS_NOTICE,
    RATE_LIMIT_SEGMENT,
    KEPT_MERGED_SEGMENT,
    REPO_ALERTS_SEGMENT,
    SESSIONS_SEGMENT,
    LAUNCH_BOT_SEGMENT,
    EXECUTORS_SEGMENT,
    AGENTS_OFFLINE_SEGMENT,
    CPU_SEGMENT,
    FILTERS_ACTIVE_SEGMENT,
    HIDDEN_BY_SHOW_SEGMENT,
]
