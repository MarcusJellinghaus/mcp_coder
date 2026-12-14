"""Action dispatch of the hub engine: two action pools with row / repo busy slots.

Normal actions run on ``hub-action`` (2 workers), ``long_running`` ones
(sessions, launches) on ``hub-action-long`` (2 workers), so a long launch never
blocks a quick action. Merge, publish and refresh are the engine's callbacks;
they run on the engine's publish worker.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import Future
from datetime import UTC, datetime
from typing import TypeVar

from mcp_coder.workflow_utils.rate_limit import as_rate_limit

from .actions.base import Action, ActionContext
from .engine_futures import resolved
from .model import IssueKey, RepoName, RowView
from .results import ActionResult
from .state import EngineState
from .workers import DaemonWorkers

__all__ = ["ActionRunner", "action_error", "as_utc"]

logger = logging.getLogger(__name__)

T = TypeVar("T")

_Slot = tuple[Action, IssueKey | None, RepoName | None]
"""An action with the row / repo whose slot it holds."""


def as_utc(when: datetime) -> datetime:
    """Return ``when`` in UTC; a naive time is taken as UTC."""
    if when.tzinfo is None:
        return when.replace(tzinfo=UTC)
    return when.astimezone(UTC)


def action_error(exc: BaseException) -> str:
    """Return the message of an action that raised; a rate limit names the reset."""
    rate_limit = as_rate_limit(exc)
    if rate_limit is None:
        return str(exc)
    if rate_limit.reset_at is None:
        return "GitHub rate limit, reset time unknown"
    return f"GitHub rate limit, resets at {as_utc(rate_limit.reset_at):%H:%M} UTC"


class ActionRunner:
    """Runs actions on two pools (normal 2, long-running 2) with row / repo busy slots."""

    def __init__(  # pylint: disable=too-many-arguments
        self,
        actions: Sequence[Action],
        state: EngineState,
        publish_workers: DaemonWorkers,
        *,
        merge: Callable[[ActionResult], None],
        publish: Callable[[], None],
        refresh: Callable[[str, bool], object],
        force: Callable[[Mapping[str, frozenset[IssueKey]]], None],
    ) -> None:
        self._actions = {action.id: action for action in actions}
        self._state = state
        self._publish_workers = publish_workers
        self._merge = merge
        self._publish = publish
        self._refresh = refresh
        self._force = force
        self._workers = DaemonWorkers("hub-action", 2)
        self._long_workers = DaemonWorkers("hub-action-long", 2)

    def run(
        self,
        action_id: str,
        key: IssueKey | None,
        repo: RepoName | None,
        ctx: ActionContext,
    ) -> Future[ActionResult]:
        """Run an action on its pool (``long_running`` → the long-running pool).

        A ``row`` action takes the row's slot (``RowMemory.busy`` = its
        ``busy_label``, published at once), a ``repo`` action the repo's slot;
        an action whose slot is taken is rejected and never submitted.

        Returns:
            A future resolving to the action's result once it is merged and
            published; ``ok=False`` for an unknown or rejected action or one
            that raised.
        """
        action = self._actions.get(action_id)
        if action is None:
            return resolved(
                ActionResult(ok=False, message=f"unknown action {action_id}")
            )
        rejected = self._take_slot(action, key, repo)
        if rejected is not None:
            return resolved(ActionResult(ok=False, message=rejected))
        row = next((r for r in ctx.snapshot.scope_rows if r.key == key), None)
        pool = self._long_workers if action.long_running else self._workers
        future: Future[ActionResult] = Future()
        slot = (action, key, repo)
        try:
            if action.scope == "row" and action.busy_label is not None:
                self._publish_workers.submit(self._publish)
            pool.submit(self._run, slot, ctx, row, future)
        except RuntimeError:
            self._free_slot(slot)
            return resolved(ActionResult(ok=False, message="hub is stopping"))
        return future

    def submit_long(self, fn: Callable[..., T], *args: object) -> Future[T]:
        """Run ``fn(*args)`` on the long-running pool (``hub-action-long``), outside any slot.

        Returns:
            The job's future.

        Raises:
            RuntimeError: The pool is shut down (the engine is stopping).
        """  # noqa: DOC502 - raised by DaemonWorkers.submit
        return self._long_workers.submit(fn, *args)

    def shutdown(self, timeout: float) -> None:
        """Stop both pools after their queued jobs; join up to ``timeout`` in total."""
        deadline = time.monotonic() + timeout
        for workers in (self._workers, self._long_workers):
            workers.shutdown(max(0.0, deadline - time.monotonic()))

    def _take_slot(
        self, action: Action, key: IssueKey | None, repo: RepoName | None
    ) -> str | None:
        """Take the row or repo slot of the action under the merge lock.

        Returns:
            ``None`` when the action may run, else why it is rejected.
        """
        if action.scope == "row":
            if key is None:
                return "row action without a row"
            if not self._state.try_start_row(key, action.busy_label):
                return "row is busy"
        elif action.scope == "repo":
            if repo is None:
                return "repo action without a repo"
            if not self._state.try_start_repo(repo):
                return "repo is busy"
        return None

    def _free_slot(self, slot: _Slot) -> None:
        """Free the slot ``_take_slot`` took (idempotent)."""
        action, key, repo = slot
        if action.scope == "row" and key is not None:
            self._state.finish_row(key)
        elif action.scope == "repo" and repo is not None:
            self._state.finish_repo(repo)

    def _run(
        self,
        slot: _Slot,
        ctx: ActionContext,
        row: RowView | None,
        future: Future[ActionResult],
    ) -> None:
        action = slot[0]
        try:
            result = action.run(ctx, row)
        except Exception as exc:  # pylint: disable=broad-exception-caught
            logger.warning("Hub action %s failed: %s", action.id, exc)
            result = ActionResult(ok=False, message=action_error(exc))
        self._publish_workers.submit(self._finish, slot, result, future)

    def _finish(
        self, slot: _Slot, result: ActionResult, future: Future[ActionResult]
    ) -> None:
        """Merge, free the slot, publish (so the busy marker is gone), resolve.

        The result's force marks are set only once merge and publish succeeded,
        before the requested refreshes start, so those runs take them.
        """
        try:
            self._merge(result)
            self._free_slot(slot)
            self._publish()
            self._force(result.force)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("Hub action result: merge failed")
        finally:
            self._free_slot(slot)
            future.set_result(result)
        for name, full in result.refresh.items():
            self._refresh(name, full)
