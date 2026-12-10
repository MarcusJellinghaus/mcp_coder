"""``launch_bot`` cycle: the coordinator dispatch cycle, run by the hub.

Runs when its signature of the published snapshot changes (``TriggeredCycle``):
the status labels and open-blocker flag of the issues of its bot-enabled
repos. While bot work is pending in those repos, it also runs on its 1-min
timer (PR-health escalations, free executor jobs, lock-skipped retries); a
timer run without pending work, or within the lock-skip back-off, dispatches
nothing and carries the previous ``BOT_SUMMARY`` over.

One ``run_dispatch_cycle`` call per run over the enabled repos with executor
settings, in config order, with ``owner="hub"`` on the shared dispatch lock.
The dispatch reads its own issue cache inside that lock, so the snapshot only
decides whether to run, never what is dispatched.
The run's outcome is the structured global fact ``BOT_SUMMARY``; the footer
renders its text, no one parses it.

Every collected ``DispatchRecord`` becomes one log line and, when its label
swap resolves, a replacement issue mirroring the coordinator's cache patch.
"""

from __future__ import annotations

import copy
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, NamedTuple

from mcp_coder.config.label_config import (
    get_labels_config_path,
    get_promotions,
    load_labels_config,
)
from mcp_coder.config.workflow_mapping import WORKFLOW_MAPPING
from mcp_coder.jenkins_operations.client import (
    JenkinsClient,
    JenkinsError,
)
from mcp_coder.mcp_workspace_github import GitHubRateLimitError, IssueData
from mcp_coder.utils.repo_config import load_repo_config, validate_repo_config
from mcp_coder.utils.user_config import get_dispatch_delay_seconds
from mcp_coder.workflow_utils.issue_helpers import has_open_blocker
from mcp_coder.workflow_utils.rate_limit import as_rate_limit
from mcp_coder.workflows.coordinator.core import DispatchResult
from mcp_coder.workflows.coordinator.cycle import (
    DispatchCycleResult,
    DispatchRecord,
)
from mcp_coder.workflows.coordinator.dispatch_lock import DispatchLockError
from mcp_coder.workflows.pr_health.checks import PR_CREATED_LABEL

from ..model import Cost, Fact, HubSnapshot, IssueKey, PartKey, RepoName
from ..repos import RepoRegistry
from ..results import CycleResult
from .base import CycleContext, Toggle, repo_full_names

LOGGER_NAME = "mcp_coder.hub.bot"
logger = logging.getLogger(LOGGER_NAME)

CYCLE_NAME = "launch_bot"

LOCK_BACKOFF_BASE = timedelta(minutes=1)
LOCK_BACKOFF_MAX = timedelta(minutes=8)
"""Back-off of timer runs after lock-skipped runs: base × 2^(skips−1), capped."""

BotSignature = frozenset[tuple[IssueKey, frozenset[str], bool]]

BotKind = Literal["dispatched", "lock_held", "rate_limited", "no_repos", "failed"]


@dataclass(frozen=True)
class BotSummary:
    """Outcome of one bot cycle run.

    Attributes:
        kind: Which path the run took.
        started: Workflow builds started (``dispatched`` only).
        failed: The dispatch stopped fail-fast after an error (``dispatched``).
        stopped: The dispatch was stopped by the stop event (``dispatched``).
        detail: The lock owner (``lock_held``) or the error text (``failed``).
    """

    kind: BotKind
    started: int = 0
    failed: bool = False
    stopped: bool = False
    detail: str = ""


BOT_SUMMARY: PartKey[BotSummary] = PartKey("bot_summary")

DispatchFn = Callable[..., DispatchCycleResult]
ClientFactory = Callable[[], JenkinsClient]
LabelPair = tuple[str, str]  # (old label, new label)
Promotion = tuple[str, str, str | None]  # (current, promotes_to, when blocked)


class BotConfigProblem(NamedTuple):
    """Why a repo's executor config can't be dispatched.

    Attributes:
        no_job_path: ``True`` when ``executor_job_path`` is missing; ``False``
            when it is set but the section fails ``validate_repo_config``.
        message: The ``validate_repo_config`` message.
    """

    no_job_path: bool
    message: str


def bot_config_problem(repo: RepoName) -> BotConfigProblem | None:
    """Return why the repo can't be dispatched, split by kind.

    Args:
        repo: Section name under ``[coordinator.repos]``.

    Returns:
        The problem, or None when the config is usable.
    """
    config = load_repo_config(repo)
    try:
        validate_repo_config(repo, config)
    except ValueError as exc:
        return BotConfigProblem(not config.get("executor_job_path"), str(exc))
    return None


def bot_config_error(repo: RepoName) -> str | None:
    """Return why the repo can't be dispatched (missing executor settings, invalid config).

    Args:
        repo: Section name under ``[coordinator.repos]``.

    Returns:
        The ``validate_repo_config`` message, or None when the config is usable.
    """
    problem = bot_config_problem(repo)
    return problem.message if problem is not None else None


def _now() -> datetime:
    """Return the current time (UTC); tests replace it."""
    return datetime.now(UTC)


def _covered(
    issues: Mapping[IssueKey, IssueData], covered: frozenset[str]
) -> list[tuple[IssueKey, IssueData]]:
    """Return the issues whose repo's casefolded full name is in ``covered``."""
    return [
        (key, issue) for key, issue in issues.items() if key[0].casefold() in covered
    ]


def bot_signature(
    issues: Mapping[IssueKey, IssueData], covered: frozenset[str]
) -> BotSignature:
    """Return what drives the bot in the ``covered`` repos.

    Per issue: its status labels (dispatch, escalation) and its open-blocker
    flag (parking). Titles, assignees and other labels never enter.

    Args:
        issues: The snapshot's issues (every shown repo).
        covered: Casefolded full names of the bot-enabled repos.

    Returns:
        One ``(key, status labels, has open blocker)`` per issue of a covered repo.
    """
    return frozenset(
        (
            key,
            frozenset(
                label for label in issue["labels"] if label.startswith("status-")
            ),
            has_open_blocker(issue),
        )
        for key, issue in _covered(issues, covered)
    )


def bot_work_pending(
    issues: Mapping[IssueKey, IssueData], covered: frozenset[str]
) -> bool:
    """Return whether a timer run may find bot work in the ``covered`` repos.

    Args:
        issues: The snapshot's issues (every shown repo).
        covered: Casefolded full names of the bot-enabled repos.

    Returns:
        True when an open issue of a covered repo carries a ``WORKFLOW_MAPPING``
        label or ``PR_CREATED_LABEL``.
    """
    return any(
        issue["state"] == "open"
        and any(
            label in WORKFLOW_MAPPING or label == PR_CREATED_LABEL
            for label in issue["labels"]
        )
        for _key, issue in _covered(issues, covered)
    )


def _summary(outcome: DispatchCycleResult) -> BotSummary:
    """Return the ``dispatched`` summary of a returned dispatch; warn on failure."""
    if outcome.failed:
        logger.warning("bot cycle failed: dispatch stopped after an error")
    return BotSummary(
        "dispatched",
        started=outcome.started,
        failed=outcome.failed,
        stopped=outcome.stopped,
    )


class LaunchBotCycle:
    """Runs the coordinator dispatch cycle for the repos with ``bot`` on."""

    name = CYCLE_NAME
    cost: Cost = "github"
    interval = timedelta(minutes=1)  # as the scheduled job: cron('* * * * *')
    toggle: Toggle = "bot"
    log_name = LOGGER_NAME
    """Logger of the engine's "cycle failed" line, so it reaches ``hub-launch.log``."""

    def __init__(self, dispatch: DispatchFn, client_factory: ClientFactory) -> None:
        self._dispatch = dispatch
        self._client_factory = client_factory
        # The engine never runs one cycle twice at once, so no lock.
        self._warned: set[tuple[RepoName, str]] = set()  # warn once per hub run
        self._skip_line: str | None = None  # last lock-skip line
        self._error_line: str | None = None  # last handled-error line
        self._lock_skips = 0  # lock-skipped runs in a row
        self._retry_at: datetime | None = None  # timer runs wait until then

    def signature(
        self,
        snapshot: HubSnapshot,
        repos: tuple[RepoName, ...],
        registry: RepoRegistry,
    ) -> object:
        """Return the ``bot_signature`` of the snapshot's issues of ``repos``.

        Returns:
            A frozenset of ``(key, status labels, has open blocker)``.
        """
        return bot_signature(snapshot.issues, repo_full_names(repos, registry))

    def run(self, ctx: CycleContext) -> CycleResult:
        """Dispatch once over the usable repos of ``ctx.repos``.

        A timer run without pending bot work in ``ctx.repos``, or before the
        lock-skip back-off has expired, dispatches nothing and returns the
        previous ``BOT_SUMMARY``. Requested runs always dispatch.

        Rate limits pause the engine via ``CycleResult.rate_limit``; Jenkins,
        lock and config errors end in a ``failed`` summary; any other
        exception propagates to the engine (``CycleState.last_error``).

        The collected records are logged on every path, a raising one included;
        their replacement issues are returned on every handled path.

        Returns:
            ``BOT_SUMMARY`` as global fact, the replacement issues, and the rate
            limit if one stopped the run.

        Raises:
            Exception: Any error other than a rate limit, ``JenkinsError``,
                ``DispatchLockError`` or ``ValueError``.
        """  # noqa: DOC502 - re-raised from the dispatch call
        now = _now()
        if not ctx.requested:
            covered = repo_full_names(ctx.repos, ctx.registry)
            if not bot_work_pending(ctx.snapshot.issues, covered) or (
                self._retry_at is not None and now < self._retry_at
            ):
                return _carry_over(ctx)
        result = self._dispatch_once(ctx)
        self._update_backoff(result, now)
        return result

    def _update_backoff(self, result: CycleResult, now: datetime) -> None:
        """Back timer runs off after a lock-skipped run; reset on any other kind."""
        fact = result.global_facts.get(BOT_SUMMARY)
        if (
            fact is not None
            and fact.value is not None
            and fact.value.kind == "lock_held"
        ):
            self._lock_skips += 1
            delay = min(
                LOCK_BACKOFF_BASE * 2 ** (self._lock_skips - 1), LOCK_BACKOFF_MAX
            )
            self._retry_at = now + delay
        else:
            self._lock_skips = 0
            self._retry_at = None

    def _dispatch_once(self, ctx: CycleContext) -> CycleResult:
        """Dispatch once over the usable repos of ``ctx.repos`` (see ``run``).

        Returns:
            The run's result.
        """  # noqa: DOC502 - re-raised from the dispatch call
        names = self._usable_repos(ctx.repos)
        if not names:
            # Neither skipped nor failed: end both line states as a normal run does.
            self._log_error(None)
            self._log_skip_line(None)
            return _result(BotSummary("no_repos"))
        records: list[DispatchRecord] = []
        rate_limit: GitHubRateLimitError | None = None
        summary: BotSummary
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
            owner = self._log_lock_skip(outcome)
            if owner is not None:
                summary = BotSummary("lock_held", detail=owner)
            else:
                summary = _summary(outcome)
        except Exception as exc:  # pylint: disable=broad-exception-caught
            rate_limit = as_rate_limit(exc)
            if rate_limit is not None:
                summary = BotSummary("rate_limited")
            elif isinstance(exc, (JenkinsError, DispatchLockError, ValueError)):
                self._log_error(f"bot cycle failed: {exc}")
                summary = BotSummary("failed", detail=str(exc))
            else:
                raise
        finally:
            # The coordinator has patched its cache for every collected record.
            issues = _apply_records(records, ctx)
        return _result(summary, rate_limit, issues)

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
            The lock owner (``"unknown holder"`` without one) when the run was
            skipped, else None.
        """
        owner: str | None = None
        line: str | None = None
        if outcome.lock_skipped:
            owner = outcome.holder.owner if outcome.holder else "unknown holder"
            line = f"lock held by {owner}"
        self._log_skip_line(line)
        return owner

    def _log_skip_line(self, line: str | None) -> None:
        """Log a lock-skip line, or the lock being free, only when it changed."""
        if line != self._skip_line:
            logger.info(line if line is not None else "dispatch lock free again")
            self._skip_line = line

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
    summary: BotSummary,
    rate_limit: GitHubRateLimitError | None = None,
    issues: dict[IssueKey, Fact[IssueData]] | None = None,
) -> CycleResult:
    """Return the cycle result carrying ``summary`` as ``BOT_SUMMARY``."""
    global_facts: dict[PartKey[Any], Fact[Any]] = {BOT_SUMMARY: Fact(summary, None)}
    return CycleResult(
        global_facts=global_facts, rate_limit=rate_limit, issues=issues or {}
    )


def _carry_over(ctx: CycleContext) -> CycleResult:
    """Return the snapshot's ``BOT_SUMMARY`` unchanged (nothing when absent)."""
    previous = ctx.snapshot.global_facts.get(BOT_SUMMARY)
    if previous is None:
        return CycleResult()
    global_facts: dict[PartKey[Any], Fact[Any]] = {BOT_SUMMARY: previous}
    return CycleResult(global_facts=global_facts)


def _label_pair(
    record: DispatchRecord, issue: IssueData, promotions: list[Promotion]
) -> LabelPair | None:
    """Return the label swap the coordinator applied for ``record``.

    dispatch: the issue's ``WORKFLOW_MAPPING`` label -> its ``next_label``;
    park: the ``promotes_to`` label on the issue -> its ``promotes_to_when_blocked``.

    Returns:
        ``(old, new)``, or None when the issue carries no matching label.
    """
    labels = issue["labels"]
    if record.kind == "park":
        for _current, target, blocked in promotions:
            if blocked and target in labels:
                return (target, blocked)
        return None
    for label in labels:
        if label in WORKFLOW_MAPPING:
            return (label, WORKFLOW_MAPPING[label]["next_label"])
    return None


def _swap(issue: IssueData, old: str, new: str) -> IssueData:
    """Return a copy of ``issue`` with ``old`` replaced by ``new``.

    The input dict and its labels list are never mutated: they are shared with
    the snapshot.
    """
    swapped = copy.copy(issue)
    labels = [label for label in issue["labels"] if label != old]
    swapped["labels"] = labels if new in labels else [*labels, new]
    return swapped


def _log_record(record: DispatchRecord, pair: LabelPair | None) -> None:
    """Log one line on ``mcp_coder.hub.bot``: ``<repo>#<n> <kind>[: reason]``.

    Park lines and ``started`` are INFO; any other dispatch result is WARNING.
    """
    if record.kind == "park":
        if pair is None:
            logger.info("%s#%d parked", record.repo, record.issue)
        else:
            logger.info("%s#%d parked: %s", record.repo, record.issue, pair[1])
        return
    result = record.result
    kind = result.value if result is not None else record.kind
    level = logging.INFO if result is DispatchResult.STARTED else logging.WARNING
    if pair is None:
        logger.log(level, "%s#%d %s", record.repo, record.issue, kind)
    else:
        workflow = WORKFLOW_MAPPING[pair[0]]["workflow"]
        logger.log(level, "%s#%d %s: %s", record.repo, record.issue, kind, workflow)


def _fetched_at(record: DispatchRecord, ctx: CycleContext) -> datetime | None:
    """Return the snapshot's read time of the record's repo; never ``now``.

    The next ``issue_cache`` poll must win the newer-read merge.
    """
    ref = ctx.registry.by_full_name(record.repo)
    state = ctx.snapshot.repos.get(ref.name) if ref is not None else None
    return state.last_fetched if state is not None else None


def _apply_records(
    records: list[DispatchRecord], ctx: CycleContext
) -> dict[IssueKey, Fact[IssueData]]:
    """Log every record; return the replacement issues (cache patches mirrored).

    Records apply in order, each on the issue as left by the previous ones.
    ``STARTED_LABEL_RATE_LIMITED`` gets no replacement (no label was written).
    The labels config is loaded only when a park record exists.

    Returns:
        Replacement issue facts keyed by the registry's issue key.
    """
    promotions: list[Promotion] = []
    if any(record.kind == "park" for record in records):
        promotions = get_promotions(load_labels_config(get_labels_config_path()))
    current: dict[IssueKey, IssueData] = {}
    out: dict[IssueKey, Fact[IssueData]] = {}
    for record in records:
        key = ctx.registry.canonical_key(record.repo, record.issue)
        issue: IssueData | None = None
        if key is not None:
            issue = current[key] if key in current else ctx.snapshot.issues.get(key)
        pair = _label_pair(record, issue, promotions) if issue is not None else None
        _log_record(record, pair)
        if (
            key is None
            or issue is None
            or pair is None
            or record.result is DispatchResult.STARTED_LABEL_RATE_LIMITED
        ):
            continue
        current[key] = _swap(issue, *pair)
        out[key] = Fact(current[key], _fetched_at(record, ctx))
    return out
