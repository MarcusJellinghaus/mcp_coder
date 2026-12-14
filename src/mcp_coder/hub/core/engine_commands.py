"""Action and settings commands of the hub engine."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from concurrent.futures import Future

from mcp_coder.services.issue_timeline import build_phases
from mcp_coder.services.issue_timeline.build_phases import BuildPhases

from .actions.base import ActionContext
from .columns.base import ColumnSpec
from .engine_actions import ActionRunner
from .engine_publish import EnginePublish
from .favourite_entries import LOCAL_FAVOURITES_KEY
from .filters import (
    COLUMN_FILTERS_KEY,
    Filters,
    filterable_columns,
    merge_column_filters,
)
from .model import IssueKey, RepoName
from .rate_budget import utc_now
from .results import ActionResult
from .rows.extra_labels import EXTRA_LABELS_KEY, clean_extra_labels
from .rows.favourites import toggle_local_favourite
from .workers import DaemonWorkers

__all__ = ["EngineCommands"]


def _load_build_phases_now(job_path: str, number: int) -> BuildPhases:
    """Load one build's phases and LLM steps with ``now`` read when the job runs.

    The long pool may be busy, so a time read at submit could be older than
    the build data and cut a running build's trailing pipeline time. The LLM
    steps are read from the hub user's MLflow store.

    Returns:
        The build's timeline: phases and LLM steps.
    """
    return build_phases.load_build_phases(job_path, number, utc_now())


class EngineCommands(EnginePublish):
    """Actions and settings setters of ``HubEngine``.

    ``HubEngine.__init__`` sets the attributes annotated here.
    """

    _action_runner: ActionRunner
    _columns: tuple[ColumnSpec, ...]
    _publish_workers: DaemonWorkers

    # ------------------------------------------------------------------ actions

    def run_action(
        self,
        action_id: str,
        key: IssueKey | None = None,
        repo: RepoName | None = None,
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
        ctx = ActionContext(
            options=self._options,
            settings=self._store.snapshot(),
            registry=self._registry[0],
            snapshot=self._snapshot,
            repo=repo,
        )
        return self._action_runner.run(action_id, key, repo, ctx)

    def load_build_phases(self, job_path: str, number: int) -> Future[BuildPhases]:
        """Load one build's timeline on the long-running pool.

        Phases from Jenkins, LLM steps from the hub user's MLflow store; each
        part fails on its own into ``phases_error`` / ``llm_error``.

        Not on the publish worker: a Jenkins or MLflow load there would stall
        every snapshot publish. Not an action: build rows are not hub rows.

        Returns:
            The load's future; already resolved with ``RuntimeError("hub is
            stopping")`` while the engine stops.
        """
        try:
            return self._action_runner.submit_long(
                _load_build_phases_now, job_path, number
            )
        except RuntimeError:
            future: Future[BuildPhases] = Future()
            future.set_exception(RuntimeError("hub is stopping"))
            return future

    def _merge_action(self, result: ActionResult) -> None:
        self._state.merge(
            None, result, registry=self._registry[0], replace_globals=False
        )

    # ------------------------------------------------------------------ settings

    def set_filters(self, filters: Filters) -> Future[None]:
        """Save the filters and re-publish without a poll.

        Returns:
            A future resolving once the re-publish ran.
        """
        self._store.update("filters", lambda _old: filters.to_dict(), notify=False)
        return self._publish_workers.submit(self._publish)

    def set_column_filters(self, mapping: Mapping[str, Sequence[str]]) -> Future[None]:
        """Save the column filters (registered columns only) and re-publish without a poll.

        ``mapping`` is the full set for the registered filterable columns: a registered
        column missing from it loses its filter, ``{}`` clears them all. Filters of columns
        not registered (dormant) are kept in ``hub.json``.

        Returns:
            A future resolving once the re-publish ran.
        """
        ids = frozenset(filterable_columns(self._columns))
        self._store.update(
            COLUMN_FILTERS_KEY,
            lambda old: merge_column_filters(old, mapping, ids),
            notify=False,
        )
        return self._publish_workers.submit(self._publish)

    def set_view_mode(self, mode_id: str) -> Future[None]:
        """Save the view mode and re-publish without a poll.

        Returns:
            A future resolving once the re-publish ran.
        """
        self._store.update("view_mode", lambda _old: mode_id, notify=False)
        return self._publish_workers.submit(self._publish)

    def set_local_favourite(self, key: IssueKey, on: bool) -> Future[None]:
        """Add (``on``) or remove a local favourite and re-publish without a poll.

        ``notify=False``: the change callback would refresh ``issue_cache`` and
        stop cycles, neither of which a favourite needs.

        Returns:
            A future resolving once the re-publish ran.
        """
        self._store.update(
            LOCAL_FAVOURITES_KEY,
            lambda old: toggle_local_favourite(old, key, on),
            notify=False,
        )
        return self._publish_workers.submit(self._publish)

    def set_extra_labels(self, labels: Sequence[str]) -> Future[None]:
        """Save the chosen labels (cleaned) and re-publish without a poll.

        ``notify=False``: the change callback would refresh ``issue_cache`` and
        stop cycles, neither of which a display option needs.

        Returns:
            A future resolving once the re-publish ran.
        """
        self._store.update(
            EXTRA_LABELS_KEY, lambda _old: clean_extra_labels(labels), notify=False
        )
        return self._publish_workers.submit(self._publish)
