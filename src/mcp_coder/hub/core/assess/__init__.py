"""Registered row contributors (``CONTRIBUTORS``); types live in ``base``."""

from __future__ import annotations

from .attention import AttentionContributor
from .base import RowContributor
from .epic import EpicContributor
from .hold import HoldContributor
from .interactive_session import InteractiveSessionContributor
from .jenkins_cell import JenkinsCellContributor
from .next_action import NextActionContributor
from .pr_cell import PrCellContributor
from .priority import PriorityContributor
from .status import StatusContributor

CONTRIBUTORS: list[RowContributor] = [
    StatusContributor(),
    PrCellContributor(),
    AttentionContributor(),
    HoldContributor(),
    JenkinsCellContributor(),
    EpicContributor(),
    PriorityContributor(),
    NextActionContributor(),
    InteractiveSessionContributor(),
]
