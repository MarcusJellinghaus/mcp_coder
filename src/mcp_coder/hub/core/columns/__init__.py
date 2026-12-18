"""Registered columns (``COLUMNS``); types live in ``base``."""

from __future__ import annotations

from .assignees import ASSIGNED_TO_COLUMN
from .author import AUTHOR_COLUMN
from .base import ColumnSpec
from .basic import (
    ISSUE_COLUMN,
    NEXT_ACTION_COLUMN,
    REPO_COLUMN,
    STATUS_COLUMN,
    TITLE_COLUMN,
)
from .blocked_by import BLOCKED_BY_COLUMN
from .jenkins import JENKINS_COLUMN
from .labels import LABELS_COLUMN
from .pr import PR_COLUMN
from .session import SESSION_COLUMN
from .tasks import TASKS_COLUMN
from .turn import TURN_COLUMN
from .work_order import WORK_ORDER_COLUMN

COLUMNS: list[ColumnSpec] = [
    REPO_COLUMN,
    ISSUE_COLUMN,
    TITLE_COLUMN,
    STATUS_COLUMN,
    WORK_ORDER_COLUMN,
    BLOCKED_BY_COLUMN,
    PR_COLUMN,
    JENKINS_COLUMN,
    SESSION_COLUMN,
    TURN_COLUMN,
    NEXT_ACTION_COLUMN,
    ASSIGNED_TO_COLUMN,
    AUTHOR_COLUMN,
    LABELS_COLUMN,
    TASKS_COLUMN,
]
