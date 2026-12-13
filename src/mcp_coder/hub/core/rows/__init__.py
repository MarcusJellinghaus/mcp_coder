"""Registered row selectors (``ROW_SELECTORS``); types live in ``base``."""

from __future__ import annotations

from .base import RowSelector
from .basic import ACTIVE_SELECTOR, ALL_OPEN_SELECTOR
from .extra_labels import EXTRA_LABELS_SELECTOR
from .favourites import FAVOURITES_SELECTOR, LOCAL_FAVOURITES_SELECTOR
from .group_members import GROUP_MEMBERS_SELECTOR
from .merged import KEPT_MERGED_SELECTOR

ROW_SELECTORS: list[RowSelector] = [
    ACTIVE_SELECTOR,
    KEPT_MERGED_SELECTOR,
    GROUP_MEMBERS_SELECTOR,
    ALL_OPEN_SELECTOR,
    FAVOURITES_SELECTOR,
    LOCAL_FAVOURITES_SELECTOR,
    EXTRA_LABELS_SELECTOR,
]
