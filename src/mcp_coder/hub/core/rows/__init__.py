"""Registered row selectors (``ROW_SELECTORS``); types live in ``base``."""

from __future__ import annotations

from .base import RowSelector
from .basic import ACTIVE_SELECTOR, ALL_OPEN_SELECTOR

ROW_SELECTORS: list[RowSelector] = [ACTIVE_SELECTOR, ALL_OPEN_SELECTOR]
