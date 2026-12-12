"""Registered row contributors (``CONTRIBUTORS``); types live in ``base``."""

from __future__ import annotations

from .attention import AttentionContributor
from .awaiting_blocker import AwaitingBlockerContributor
from .base import RowContributor
from .epic import EpicContributor
from .hold import HoldContributor
from .interactive_session import InteractiveSessionContributor
from .jenkins_cell import JenkinsCellContributor
from .jenkins_mismatch import JenkinsMismatchContributor
from .kept_merged import KeptMergedContributor
from .next_action import NextActionContributor
from .pr_cell import PrCellContributor
from .priority import PriorityContributor
from .relations import RelationsContributor
from .status import StatusContributor
from .tasks import TasksContributor
from .unowned import UnownedContributor
from .work_order import WorkOrderContributor

CONTRIBUTORS: list[RowContributor] = [
    StatusContributor(),
    PrCellContributor(),
    AttentionContributor(),
    TasksContributor(),
    HoldContributor(),
    RelationsContributor(),
    WorkOrderContributor(),
    UnownedContributor(),
    JenkinsCellContributor(),
    JenkinsMismatchContributor(),
    EpicContributor(),
    PriorityContributor(),
    InteractiveSessionContributor(),
    AwaitingBlockerContributor(),
    NextActionContributor(),
    KeptMergedContributor(),
]
