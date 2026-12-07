"""``launch_bot`` cycle: the coordinator dispatch cycle, run by the hub.

One ``run_dispatch_cycle`` call per run over the enabled repos with executor
settings, in config order, with ``owner="hub"`` on the shared dispatch lock.
The run's outcome is the plain-text global fact ``BOT_SUMMARY``.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from mcp_coder.jenkins_operations.client import (
    JenkinsClient,
    JenkinsError,
)
from mcp_coder.mcp_workspace_github import GitHubRateLimitError
from mcp_coder.utils.repo_config import load_repo_config, validate_repo_config
from mcp_coder.utils.user_config import get_dispatch_delay_seconds
from mcp_coder.workflow_utils.rate_limit import as_rate_limit
from mcp_coder.workflows.coordinator.cycle import (
    DispatchCycleResult,
    DispatchRecord,
)
from mcp_coder.workflows.coordinator.dispatch_lock import DispatchLockError

from ..model import Cost, Fact, PartKey, RepoName
from ..results import CycleResult
from .base import CycleContext, Toggle

logger = logging.getLogger("mcp_coder.hub.bot")

CYCLE_NAME = "launch_bot"
BOT_SUMMARY: PartKey[str] = PartKey("bot_summary")

NO_REPOS = "no repo with executor settings"

DispatchFn = Callable[..., DispatchCycleResult]
ClientFactory = Callable[[], JenkinsClient]


def bot_config_error(repo: RepoName) -> str | None:
    """Return why the repo can't be dispatched (missing executor settings, invalid config).

    Args:
        repo: Section name under ``[coordinator.repos]``.

    Returns:
        The ``validate_repo_config`` message, or None when the config is usable.
    """
    try:
        validate_repo_config(repo, load_repo_config(repo))
    except ValueError as exc:
        return str(exc)
    return None


def _summary(outcome: DispatchCycleResult) -> str:
    """Return ``"<n> started"`` plus ``", failed"`` / ``", stopped"``."""
    text = f"{outcome.started} started"
    if outcome.failed:
        logger.warning("bot cycle failed: dispatch stopped after an error")
        text += ", failed"
    if outcome.stopped:
        text += ", stopped"
    return text


class LaunchBotCycle:
    """Runs the coordinator dispatch cycle for the repos with ``bot`` on."""

    name = CYCLE_NAME
    cost: Cost = "github"
    interval = timedelta(minutes=1)  # as the scheduled job: cron('* * * * *')
    toggle: Toggle = "bot"

    def __init__(self, dispatch: DispatchFn, client_factory: ClientFactory) -> None:
        self._dispatch = dispatch
        self._client_factory = client_factory
        # The engine never runs one cycle twice at once, so no lock.
        self._warned: set[tuple[RepoName, str]] = set()  # warn once per hub run
        self._skip_line: str | None = None  # last lock-skip line
        self._error_line: str | None = None  # last handled-error line

    def run(self, ctx: CycleContext) -> CycleResult:
        """Dispatch once over the usable repos of ``ctx.repos``.

        Rate limits pause the engine via ``CycleResult.rate_limit``; Jenkins,
        lock and config errors end in a ``"failed: ..."`` summary; any other
        exception propagates to the engine (``CycleState.last_error``).

        Returns:
            ``BOT_SUMMARY`` as global fact, and the rate limit if one stopped the run.

        Raises:
            Exception: Any error other than a rate limit, ``JenkinsError``,
                ``DispatchLockError`` or ``ValueError``.
        """  # noqa: DOC502 - re-raised from the dispatch call
        names = self._usable_repos(ctx.repos)
        if not names:
            return _result(NO_REPOS)
        records: list[DispatchRecord] = []
        rate_limit: GitHubRateLimitError | None = None
        try:
            outcome = self._dispatch(
                list(names),
                self._client_factory(),
                force_refresh=False,
                log_level="INFO",
                delay=get_dispatch_delay_seconds(),
                stop=ctx.stop,
                records=records,
                owner="hub",
            )
            self._log_error(None)
            summary = self._log_lock_skip(outcome) or _summary(outcome)
        except Exception as exc:  # pylint: disable=broad-exception-caught
            rate_limit = as_rate_limit(exc)
            if rate_limit is not None:
                summary = "rate limited"
            elif isinstance(exc, (JenkinsError, DispatchLockError, ValueError)):
                self._log_error(f"bot cycle failed: {exc}")
                summary = f"failed: {exc}"
            else:
                raise
        return _result(summary, rate_limit)

    def _usable_repos(self, repos: tuple[RepoName, ...]) -> list[RepoName]:
        """Return the repos without a config error; warn once per (repo, message).

        Returns:
            The usable repos, in the order of ``repos``.
        """
        usable: list[RepoName] = []
        for repo in repos:
            error = bot_config_error(repo)
            if error is None:
                usable.append(repo)
                continue
            if (repo, error) not in self._warned:
                self._warned.add((repo, error))
                logger.warning("bot skips %s: %s", repo, error)
        return usable

    def _log_lock_skip(self, outcome: DispatchCycleResult) -> str | None:
        """Log the lock-skip line when it changed since the last run.

        Returns:
            ``"lock held by <owner>"`` when the run was skipped, else None.
        """
        line: str | None = None
        if outcome.lock_skipped:
            owner = outcome.holder.owner if outcome.holder else "unknown holder"
            line = f"lock held by {owner}"
        if line != self._skip_line:
            logger.info(line if line is not None else "dispatch lock free again")
            self._skip_line = line
        return line

    def _log_error(self, line: str | None) -> None:
        """Log a handled-error line, or the recovery, only when it changed."""
        if line == self._error_line:
            return
        if line is None:
            logger.info("bot cycle running again")
        else:
            logger.warning(line)
        self._error_line = line


def _result(
    summary: str, rate_limit: GitHubRateLimitError | None = None
) -> CycleResult:
    """Return the cycle result carrying ``summary`` as ``BOT_SUMMARY``."""
    global_facts: dict[PartKey[Any], Fact[Any]] = {BOT_SUMMARY: Fact(summary, None)}
    return CycleResult(global_facts=global_facts, rate_limit=rate_limit)
