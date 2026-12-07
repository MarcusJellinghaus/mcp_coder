"""Registered actions (``ACTIONS``); types live in ``base``."""

from __future__ import annotations

from .base import Action
from .menu import OPEN_CONFIG, REPOS, RUN_VERIFY
from .open_pr import OPEN_PR
from .refresh import FULL_REFRESH, REFRESH

ACTIONS: list[Action] = [
    REFRESH,
    FULL_REFRESH,
    REPOS,
    OPEN_CONFIG,
    RUN_VERIFY,
    OPEN_PR,
]
