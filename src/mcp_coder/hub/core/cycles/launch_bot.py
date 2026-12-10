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
import dataclasses
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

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
from ..settings import Settings
from ..sources.jenkins import EXECUTORS
from .base import CycleContext, Toggle, repo_full_names

logger = logging.getLogger("mcp_coder.hub.bot")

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
        pid: Lock holder PID (``lock_held``).
        since: First skipped run time in a row (``lock_held``).
        lock_warned: True when lock held >= 5 min with pending work.
        skipped_config: Repos skipped due to invalid executor config.
        waiting_issues: Pickup issues waiting > 10 min with idle executors.
    """

    kind: BotKind
    started: int = 0
    failed: bool = False
    stopped: bool = False
    detail: str = ""
    pid: int | None = None
    since: datetime | None = None
    lock_warned: bool = False
    skipped_config: tuple[tuple[RepoName, str], ...] = ()
    waiting_issues: tuple[str, ...] = ()


BOT_SUMMARY: PartKey[BotSummary] = PartKey("bot_summary")

DispatchFn = Callable[..., DispatchCycleResult]
ClientFactory = Callable[[], JenkinsClient]
LabelPair = tuple[str, str]  # (old label, new label)
Promotion = tuple[str, str, str | None]  # (current, promotes_to, when blocked)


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

    def __init__(self, dispatch: DispatchFn, client_factory: ClientFactory) -> None:
        self._dispatch = dispatch
        self._client_factory = client_factory
        # The engine never runs one cycle twice at once, so no lock.
        self._warned: set[tuple[RepoName, str]] = set()  # warn once per hub run
        self._skip_line: str | None = None  # last lock-skip line
        self._error_line: str | None = None  # last handled-error line
        self._lock_skips = 0  # lock-skipped runs in a row
        self._retry_at: datetime | None = None  # timer runs wait until then
        self._lock_since: datetime | None = None
        self._lock_warned = False
        self._pickup_first_seen: dict[IssueKey, datetime] = {}
        self._zero_started_runs = 0
        self._waiting_warned: tuple[str, ...] = ()
        self._last_outcome: str | None = None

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
        covered = repo_full_names(ctx.repos, ctx.registry)
        pending = bot_work_pending(ctx.snapshot.issues, covered)
        if not ctx.requested:
            if not pending:
                self._lock_since = None
                self._lock_warned = False
                return _carry_over(ctx)
            if self._retry_at is not None and now < self._retry_at:
                prev_fact = ctx.snapshot.global_facts.get(BOT_SUMMARY)
                if (
                    prev_fact is not None
                    and prev_fact.value is not None
                    and prev_fact.value.kind == "lock_held"
                    and self._lock_since is not None
                    and now - self._lock_since >= timedelta(minutes=5)
                    and not self._lock_warned
                ):
                    self._lock_warned = True
                    self._warn_lock_held(
                        prev_fact.value.detail, prev_fact.value.pid, self._lock_since
                    )
                    return _result(
                        dataclasses.replace(prev_fact.value, lock_warned=True)
                    )
                return _carry_over(ctx)
        result = self._dispatch_once(ctx, now, covered, pending)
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

    def _dispatch_once(
        self,
        ctx: CycleContext,
        now: datetime,
        covered: frozenset[str],
        pending: bool,
    ) -> CycleResult:
        """Dispatch once over the usable repos of ``ctx.repos`` (see ``run``).

        Returns:
            The run's result.
        """  # noqa: DOC502 - re-raised from the dispatch call
        names, skipped_config = self._usable_repos(ctx.repos, ctx.settings)
        if not names:
            # Neither skipped nor failed: end both line states as a normal run does.
            self._log_error(None)
            self._log_skip_line(None)
            self._clear_lock_warning()
            summary = BotSummary("no_repos", skipped_config=skipped_config)
            self._log_outcome(summary)
            return _result(summary)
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
            owner = self._log_lock_skip(outcome)
            if owner is not None:
                pid = outcome.holder.pid if outcome.holder else None
                if self._lock_since is None:
                    self._lock_since = now
                if (
                    pending
                    and now - self._lock_since >= timedelta(minutes=5)
                    and not self._lock_warned
                ):
                    self._lock_warned = True
                    self._warn_lock_held(owner, pid, self._lock_since)
                summary = BotSummary(
                    "lock_held",
                    detail=owner,
                    pid=pid,
                    since=self._lock_since,
                    lock_warned=self._lock_warned,
                    skipped_config=skipped_config,
                )
            else:
                self._clear_lock_warning()
                summary = dataclasses.replace(
                    _summary(outcome), skipped_config=skipped_config
                )
                summary = self._update_waiting_work(summary, ctx, covered, now)
        except Exception as exc:  # pylint: disable=broad-exception-caught
            rate_limit = as_rate_limit(exc)
            if rate_limit is not None:
                self._clear_lock_warning()
                summary = BotSummary("rate_limited", skipped_config=skipped_config)
            elif isinstance(exc, (JenkinsError, DispatchLockError, ValueError)):
                self._clear_lock_warning()
                self._log_error(f"bot cycle failed: {exc}")
                summary = BotSummary(
                    "failed", detail=str(exc), skipped_config=skipped_config
                )
            else:
                raise
        finally:
            # The coordinator has patched its cache for every collected record.
            issues = _apply_records(records, ctx)
        self._log_outcome(summary)
        return _result(summary, rate_limit, issues)

    @staticmethod
    def _warn_lock_held(owner: str, pid: int | None, since: datetime) -> None:
        since_str = f"{since.astimezone():%H:%M}"
        pid_str = f" (pid {pid})" if pid is not None else ""
        logger.warning(
            "Launch bot has not dispatched since %s: the dispatch lock is held by %s%s. "
            "The scheduled coordinator job dispatches meanwhile; disable it to let the hub dispatch.",
            since_str,
            owner,
            pid_str,
        )

    def _clear_lock_warning(self) -> None:
        if self._lock_warned:
            logger.info("Launch bot dispatch lock warning cleared")
        self._lock_since = None
        self._lock_warned = False

    def _update_waiting_work(
        self,
        summary: BotSummary,
        ctx: CycleContext,
        covered: frozenset[str],
        now: datetime,
    ) -> BotSummary:
        if summary.started > 0:
            self._zero_started_runs = 0
            self._pickup_first_seen.clear()
            self._waiting_warned = ()
            return summary
        self._zero_started_runs += 1
        active_pickup: set[IssueKey] = set()
        for key, issue in _covered(ctx.snapshot.issues, covered):
            if issue["state"] == "open" and any(
                label in WORKFLOW_MAPPING for label in issue["labels"]
            ):
                active_pickup.add(key)
                self._pickup_first_seen.setdefault(key, now)
        for key in list(self._pickup_first_seen):
            if key not in active_pickup:
                del self._pickup_first_seen[key]
        exec_fact = ctx.snapshot.global_facts.get(EXECUTORS)
        idle = (
            exec_fact is not None
            and exec_fact.error is None
            and exec_fact.value is not None
            and exec_fact.value.summary.busy_executors == 0
            and exec_fact.value.summary.queue_length == 0
        )
        if idle and self._zero_started_runs >= 1:
            over_10m = tuple(
                f"{k[0]}#{k[1]}"
                for k, seen in sorted(self._pickup_first_seen.items())
                if now - seen > timedelta(minutes=10)
            )
            if over_10m:
                if over_10m != self._waiting_warned:
                    self._waiting_warned = over_10m
                    logger.warning(
                        "Launch bot has work waiting >10m with idle executors and 0 started: %s",
                        ", ".join(over_10m),
                    )
                return dataclasses.replace(summary, waiting_issues=over_10m)
        self._waiting_warned = ()
        return summary

    def _log_outcome(self, summary: BotSummary) -> None:
        if summary.kind == "dispatched":
            text = f"started {summary.started}" if summary.started > 0 else "0 started"
        elif summary.kind == "lock_held":
            text = f"lock held by {summary.detail}"
        elif summary.kind == "no_repos":
            text = "no usable repo"
        elif summary.kind == "failed":
            text = f"failed: {summary.detail}"
        else:
            text = "rate limited"
        if text != self._last_outcome:
            logger.info("bot cycle: %s", text)
            self._last_outcome = text

    def _usable_repos(
        self, repos: tuple[RepoName, ...], settings: Settings
    ) -> tuple[list[RepoName], tuple[tuple[RepoName, str], ...]]:
        """Return the repos without a config error; warn once per (repo, message).

        Repos without ``executor_job_path`` are skipped quietly (INFO, not counted)
        unless ``repos.<repo>.bot`` was explicitly set to ``True``.

        Returns:
            ``(usable, skipped_config)`` in the order of ``repos``.
        """
        usable: list[RepoName] = []
        skipped: list[tuple[RepoName, str]] = []
        repos_data = settings.data.get("repos", {})
        for repo in repos:
            cfg = load_repo_config(repo)
            explicit_bot = (
                isinstance(repos_data, Mapping)
                and isinstance(repos_data.get(repo), Mapping)
                and repos_data[repo].get("bot") is True
            )
            if not cfg.get("executor_job_path") and not explicit_bot:
                if (repo, "no_executor") not in self._warned:
                    self._warned.add((repo, "no_executor"))
                    logger.info(
                        "bot skips %s: no executor_job_path configured", repo
                    )
                continue
            error = bot_config_error(repo)
            if error is None:
                usable.append(repo)
                continue
            skipped.append((repo, error))
            if (repo, error) not in self._warned:
                self._warned.add((repo, error))
                logger.warning("bot skips %s: %s", repo, error)
        return usable, tuple(skipped)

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
