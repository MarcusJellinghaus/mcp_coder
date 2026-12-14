"""Qt-free types the window and UI extensions are typed against.

No PySide6 import: Qt-free tests and the Qt modules both import this module.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import Future
from typing import Protocol

from mcp_coder.hub.core.columns.base import ColumnSpec
from mcp_coder.hub.core.model import IssueKey, RepoName
from mcp_coder.hub.core.results import ActionResult, RefreshOutcome
from mcp_coder.hub.core.ui_registry import ToggleTarget
from mcp_coder.services.issue_timeline.build_phases import BuildPhases

__all__ = ["HubEngineLike", "RunAction", "UiActionHandler", "locked_by_no_launch"]

_LAUNCH_TOGGLES = ("interactive", "bot")


class HubEngineLike(ToggleTarget, Protocol):
    """What the window and UI extensions call on an engine.

    ``HubEngine`` and the test ``FakeEngine`` both satisfy it structurally.
    """

    @property
    def columns(self) -> Sequence[ColumnSpec]:
        """The registered columns, in display order."""

    @property
    def log_handlers(self) -> Mapping[str, logging.Handler]:
        """The engine's log handlers by id."""

    def run_action(
        self,
        action_id: str,
        key: IssueKey | None = None,
        repo: RepoName | None = None,
    ) -> Future[ActionResult]:
        """Run a registered action; the future resolves to its result."""

    def load_build_phases(self, job_path: str, number: int) -> Future[BuildPhases]:
        """Load one build's phase timeline; the future resolves off the UI thread."""

    def refresh(
        self, source: str | None = None, full: bool = False
    ) -> Future[RefreshOutcome]:
        """Poll one source (or every enabled one) now, bypassing the policy."""

    def set_view_mode(self, mode_id: str) -> Future[None]:
        """Save the view mode and re-publish without a poll."""

    def set_column_filters(self, mapping: Mapping[str, Sequence[str]]) -> Future[None]:
        """Save the column filters and re-publish without a poll."""

    def set_local_favourite(self, key: IssueKey, on: bool) -> Future[None]:
        """Add or remove a local favourite and re-publish without a poll."""

    def set_extra_labels(self, labels: Sequence[str]) -> Future[None]:
        """Save the labels shown in addition and re-publish without a poll."""

    def stop(self) -> None:
        """Stop the engine's threads."""


RunAction = Callable[[str, IssueKey | None, RepoName | None], None]
"""Sends an action through the window (``HubMainWindow.run_action``); never blocks."""

UiActionHandler = Callable[
    [ActionResult, IssueKey | None, RepoName | None, HubEngineLike, RunAction], None
]
"""Runs on the UI thread after an action of its id ends, for any ``ok``.

Arguments: the result, the row key (``None`` for a global or repo action),
the target repo, the engine and the window's ``RunAction``.
"""


def locked_by_no_launch(key: str) -> bool:
    """Return whether ``--no-launch`` locks the ``hub.json`` toggle at ``key``.

    Locked: ``launch.*`` and the per-repo ``repos.<name>.interactive`` /
    ``repos.<name>.bot`` toggles. The toolbar and the repo dialog both use
    this one rule.
    """
    parts = key.split(".")
    if parts[0] == "launch":
        return True
    return parts[0] == "repos" and len(parts) == 3 and parts[2] in _LAUNCH_TOGGLES
