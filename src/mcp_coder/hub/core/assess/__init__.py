"""Registered row contributors (``CONTRIBUTORS``); types live in ``base``."""

from __future__ import annotations

from .attention import AttentionContributor
from .base import RowContributor
from .hold import HoldContributor
from .next_action import NextActionContributor
from .pr_cell import PrCellContributor
from .status import StatusContributor

CONTRIBUTORS: list[RowContributor] = [
    StatusContributor(),
    PrCellContributor(),
    AttentionContributor(),
    HoldContributor(),
    NextActionContributor(),
]
