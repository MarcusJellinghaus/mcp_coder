"""Registered row contributors (``CONTRIBUTORS``); types live in ``base``."""

from __future__ import annotations

from .base import RowContributor
from .next_action import NextActionContributor
from .status import StatusContributor

CONTRIBUTORS: list[RowContributor] = [StatusContributor(), NextActionContributor()]
