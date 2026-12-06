"""Registered footer segments (``SEGMENTS``); types live in ``base``."""

from __future__ import annotations

from .base import FooterSegment
from .basic import ENGINE_STATE, LAST_FETCH

SEGMENTS: list[FooterSegment] = [LAST_FETCH, ENGINE_STATE]
