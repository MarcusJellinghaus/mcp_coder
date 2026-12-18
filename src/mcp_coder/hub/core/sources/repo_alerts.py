"""``repo_alerts`` source: open security alerts per shown repo as global fact.

Reads through the alerts cache shared with the coordinator. The source runs
once at start (non-forced, so a fresh cache entry costs no request); after
that only a full poll (Shift+F5, the dialog's Refresh) reads again, forced.
A rate limit propagates, so the engine pauses and keeps the old fact.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

from mcp_coder.mcp_workspace_github import (
    BaseGitHubManager,
    RepoAlerts,
    get_repo_alerts,
)
from mcp_coder.workflow_utils.rate_limit import raise_if_rate_limited

from ..model import Fact, PartKey, RepoName
from ..rate_budget import utc_now
from ..results import SourceResult
from ..settings import Settings
from .base import PollContext

SOURCE_NAME = "repo_alerts"

ACTION_ID = "security_alerts_dialog"
"""Global action opening the Security alerts dialog.

Declared here so the footer segment and the action share it without the
``footer`` package importing ``actions``.
"""


@dataclass(frozen=True)
class RepoAlertsEntry:
    """One repo's alerts: ``alerts`` is ``None`` until a read succeeded."""

    alerts: RepoAlerts | None
    error: str | None = None


REPO_ALERTS: PartKey[Mapping[RepoName, RepoAlertsEntry]] = PartKey(SOURCE_NAME)


def _read(repo_url: str, force: bool) -> RepoAlerts:
    """Return the repo's open security alerts through the shared cache."""
    return get_repo_alerts(BaseGitHubManager(repo_url=repo_url), force=force)


class RepoAlertsSource:
    """Reads the security alerts of every shown repo once, then on full polls."""

    name = SOURCE_NAME
    cost: Literal["github"] = "github"
    # Runs once at start; timedelta.max would overflow the interval factor.
    interval = timedelta(days=3650)
    after: tuple[str, ...] = ()

    def __init__(
        self,
        *,
        read: Callable[[str, bool], RepoAlerts] = _read,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._read = read
        self._clock = clock
        # A source never runs concurrently with itself, so no lock.
        self._entries: dict[RepoName, RepoAlertsEntry] | None = None

    def enabled(self, settings: Settings) -> bool:
        """Return ``True``; the Show setting is applied per repo in ``poll``."""
        del settings
        return True

    def poll(self, ctx: PollContext) -> SourceResult:
        """Read the alerts of every shown repo, unless already read and not full.

        A repo whose read fails (not a rate limit) keeps its previous alerts
        and carries the error. A non-full poll after the first read re-reads
        only the repos still without alerts (their reads failed), so F5
        retries them until one read succeeds; the others keep their entry.

        Returns:
            ``REPO_ALERTS`` as global fact; nothing when the poll is not full
            and every held repo has alerts.

        Raises:
            GitHubRateLimitError: A read hit a rate limit.
        """  # noqa: DOC502 - raised via raise_if_rate_limited
        previous = self._entries or {}
        retry: set[RepoName] | None = None
        if self._entries is not None and not ctx.full:
            retry = {name for name, entry in previous.items() if entry.alerts is None}
            if not retry:
                return SourceResult()
        entries: dict[RepoName, RepoAlertsEntry] = {}
        for ref in ctx.repos.refs:
            if not ctx.settings.get(f"repos.{ref.name}.show"):
                continue
            if retry is not None and ref.name not in retry:
                if (held := previous.get(ref.name)) is not None:
                    entries[ref.name] = held
                continue
            try:
                entries[ref.name] = RepoAlertsEntry(self._read(ref.repo_url, ctx.full))
            except Exception as exc:  # pylint: disable=broad-exception-caught  # per-repo error is shown, not fatal
                raise_if_rate_limited(exc)
                old = previous.get(ref.name)
                entries[ref.name] = RepoAlertsEntry(
                    old.alerts if old else None, str(exc)
                )
        self._entries = entries
        global_facts: dict[PartKey[Any], Fact[Any]] = {
            REPO_ALERTS: Fact(entries, self._clock())
        }
        return SourceResult(global_facts=global_facts)
