"""``tasks`` contributor: the Tasks column's value (open / total checkbox tasks).

Reads the cached issue ``body``; no GitHub call. Runs on context rows too.
Rows whose body holds no task get no cell.

The memo is a stated exception to contributor purity: re-parsing every body
on every publish is avoidable work. A new publish is detected by
``AssessContext`` identity (it is built once per publish; ``ctx.now`` repeats
under ``FakeClock``). The stored body itself is the memo key check, since
``updated_at`` is unreliable. After a publish the memo holds only that
publish's keys. No lock: all publishes run on the single ``hub-publish``
worker.
"""

from __future__ import annotations

from ..model import AssessContext, CellKey, IssueKey, RowFacts
from ..tasks import TaskCount, count_tasks
from .base import RowDraft

TASKS: CellKey[TaskCount] = CellKey("tasks")


class TasksContributor:
    """Sets ``TASKS`` from the cached body; memoised per issue (see module docstring)."""

    name = "tasks"
    order = 130

    def __init__(self) -> None:
        self._last_ctx: AssessContext | None = None
        self._previous: dict[IssueKey, tuple[str, TaskCount | None]] = {}
        self._current: dict[IssueKey, tuple[str, TaskCount | None]] = {}

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Set the Tasks cell when the body has at least one task."""
        if ctx is not self._last_ctx:
            self._last_ctx = ctx
            self._previous, self._current = self._current, {}
        body = facts.issue.value["body"] if facts.issue.value is not None else ""
        hit = self._previous.get(facts.key)
        count = hit[1] if hit is not None and hit[0] == body else count_tasks(body)
        self._current[facts.key] = (body, count)
        if count is not None:
            draft.set_cell(TASKS, count)
