"""Registered row selectors (``ROW_SELECTORS``); types live in ``base``."""

from __future__ import annotations

from .base import RowSelector
from .basic import ACTIVE_SELECTOR, ALL_OPEN_SELECTOR
from .favourites import FAVOURITES_SELECTOR
from .group_members import GROUP_MEMBERS_SELECTOR

ROW_SELECTORS: list[RowSelector] = [
    ACTIVE_SELECTOR,
    GROUP_MEMBERS_SELECTOR,
    ALL_OPEN_SELECTOR,
    FAVOURITES_SELECTOR,
]
