"""Registered columns (``COLUMNS``); types live in ``base``."""

from __future__ import annotations

from .base import ColumnSpec
from .basic import (
    ISSUE_COLUMN,
    NEXT_ACTION_COLUMN,
    REPO_COLUMN,
    STATUS_COLUMN,
    TITLE_COLUMN,
)
from .jenkins import JENKINS_COLUMN
from .pr import PR_COLUMN
from .session import SESSION_COLUMN
from .tasks import TASKS_COLUMN

COLUMNS: list[ColumnSpec] = [
    REPO_COLUMN,
    ISSUE_COLUMN,
    TITLE_COLUMN,
    STATUS_COLUMN,
    PR_COLUMN,
    JENKINS_COLUMN,
    SESSION_COLUMN,
    NEXT_ACTION_COLUMN,
    TASKS_COLUMN,
]
