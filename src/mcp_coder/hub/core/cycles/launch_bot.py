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
renders its text, no one parses it. Every run but a carry-over also logs its
``outcome_line`` on ``mcp_coder.hub.bot`` when the text changed.

After every run, carry-overs included, ``BotSummary.warning`` says why the bot
dispatches nothing for longer than expected: the dispatch lock held for
``LOCK_WARN_AFTER`` with bot work pending, or pickup issues waiting longer than
``WAITING_WARN_AFTER`` while the executors are idle and the last run started
nothing. A new warning kind logs one WARNING, its end one INFO line.

Every collected ``DispatchRecord`` becomes one log line and, when its label
swap resolves, a replacement issue mirroring the coordinator's cache patch.
"""

from __future__ import annotations

import copy
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, NamedTuple

from mcp_coder.config.label_config import (
    get_ignore_label_names,
    get_labels_config_path,
    get_promotions,
    load_labels_config,
)
from mcp_coder.config.workflow_mapping import WORKFLOW_MAPPING
from mcp_coder.jenkins_operations.client import (
    JenkinsClient,
    JenkinsError,
)
from mcp_coder.jenkins_operations.label_mismatch import executors_idle
from mcp_coder.mcp_workspace_github import GitHubRateLimitError, IssueData
from mcp_coder.utils.repo_config import load_repo_config, validate_repo_config
from mcp_coder.utils.user_config import get_dispatch_delay_seconds
from mcp_coder.workflow_utils.issue_helpers import has_open_blocker, ignore_reason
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
from ..sources.jenkins import EXECUTORS
from .base import CycleContext, Toggle, repo_full_names

LOGGER_NAME = "mcp_coder.hub.bot"
logger = logging.getLogger(LOGGER_NAME)

CYCLE_NAME = "launch_bot"

LOCK_BACKOFF_BASE = timedelta(minutes=1)
LOCK_BACKOFF_MAX = timedelta(minutes=8)
"""Back-off of timer runs after lock-skipped runs: base × 2^(skips−1), capped."""

LOCK_WARN_AFTER = timedelta(minutes=5)
"""Lock-skipped streak with bot work pending that raises the ``lock`` warning."""
WAITING_WARN_AFTER = timedelta(minutes=10)
"""Wait of a pickup issue with idle executors that raises the ``waiting`` warning."""

BotSignature = frozenset[tuple[IssueKey, frozenset[str], bool]]

BotKind = Literal["dispatched", "lock_held", "rate_limited", "no_repos", "failed"]
WarningKind = Literal["lock", "waiting"]


@dataclass(frozen=True)
class BotSummary:
    """Outcome of one bot cycle run.

    Attributes:
        kind: Which path the run took.
        started: Workflow builds started (``dispatched`` only).
        failed: The dispatch stopped fail-fast after an error (``dispatched``).
        stopped: The dispatch was stopped by the stop event (``dispatched``).
        detail: The lock owner (``lock_held``) or the error text (``failed``).
        skipped: ``(repo, config error)`` of every repo this run left out.
        pid: The lock holder's pid (``lock_held``), when known.
        since: Time of the first lock-skipped run in a row (``lock_held``).
        warning: Why the bot dispatches nothing for longer than expected;
            None while nothing is wrong. Set after every run, carry-overs too.
    """

    kind: BotKind
    started: int = 0
    failed: bool = False
    stopped: bool = False
    detail: str = ""
    skipped: tuple[tuple[str, str], ...] = ()
    pid: int | None = None
    since: datetime | None = None
    warning: str | None = None


BOT_SUMMARY: PartKey[BotSummary] = PartKey("bot_summary")

DispatchFn = Callable[..., DispatchCycleResult]
ClientFactory = Callable[[], JenkinsClient]
LabelPair = tuple[str, str]  # (old label, new label)
Promotion = tuple[str, str, str | None]  # (current, promotes_to, when blocked)


class BotConfigProblem(NamedTuple):
    """Why a repo's executor config can't be dispatched.

    Attributes:
        no_job_path: ``True`` when ``executor_job_path`` is missing; ``False``
            when it is set but the section fails ``validate_repo_config``, or
            when the section can't be read.
        message: The ``load_repo_config`` / ``validate_repo_config`` message.
    """

    no_job_path: bool
    message: str


def bot_config_problem(repo: RepoName) -> BotConfigProblem | None:
    """Return why the repo can't be dispatched, split by kind.

    A ``ValueError`` from reading the section (e.g. a wrong-typed key) is a
    problem of this repo only, so it never fails the whole bot cycle.

    Args:
        repo: Section name under ``[coordinator.repos]``.

    Returns:
        The problem, or None when the config is usable.
    """
    try:
        config = load_repo_config(repo)
    except ValueError as exc:
        return BotConfigProblem(False, str(exc))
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


def outcome_line(summary: BotSummary) -> tuple[int, str]:
    """Return the log level and text of a run's outcome.

    The text carries no pid or time, so a lock holder restarting every minute
    does not change it.

    Returns:
        ``(level, text)``: ``started N`` / ``0 started`` (``, failed``,
        ``, stopped``), ``lock held by <owner>``, ``rate limited`` or
        ``no usable repo`` at INFO; ``failed: <detail>`` at WARNING.
    """
    if summary.kind == "lock_held":
        return logging.INFO, f"lock held by {summary.detail}"
    if summary.kind == "rate_limited":
        return logging.INFO, "rate limited"
    if summary.kind == "no_repos":
        return logging.INFO, "no usable repo"
    if summary.kind == "failed":
        return logging.WARNING, f"failed: {summary.detail}"
    text = f"started {summary.started}" if summary.started else "0 started"
    if summary.failed:
        text += ", failed"
    if summary.stopped:
        text += ", stopped"
    return logging.INFO, text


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
        self._outcome: str | None = None  # last logged outcome line
        self._lock_since: datetime | None = None  # first lock-skipped run in a row
        self._lock_skips = 0  # lock-skipped runs in a row
        self._retry_at: datetime | None = None  # timer runs wait until then
        self._warning_kind: WarningKind | None = None  # last logged warning kind
        self._pickup_since: dict[IssueKey, datetime] = {}  # first seen waiting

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

        Every returned ``BOT_SUMMARY``, a carried-over one included, gets its
        ``warning`` from ``_with_warning``. A carry-over without pending work
        ends the lock-skipped streak.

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
        if not ctx.requested and (
            not pending or (self._retry_at is not None and now < self._retry_at)
        ):
            if not pending:
                self._lock_since = None
            return self._with_warning(_carry_over(ctx), ctx, pending, now)
        result = self._dispatch_once(ctx, now)
        self._update_backoff(result, now)
        return self._with_warning(result, ctx, pending, now)

    def _with_warning(
        self, result: CycleResult, ctx: CycleContext, pending: bool, now: datetime
    ) -> CycleResult:
        """Set the summary's ``warning``; log when the warning kind changes.

        The lock rule wins over the waiting rule. A new kind logs its text at
        WARNING; its disappearance logs one INFO line.

        Returns:
            ``result`` with the warning on its ``BOT_SUMMARY``; unchanged
            without a summary.
        """
        fact = result.global_facts.get(BOT_SUMMARY)
        if fact is None or fact.value is None:
            return result
        summary: BotSummary = fact.value
        tracked = self._track_pickup(result, ctx, summary, now)
        kind: WarningKind | None = None
        text = self._lock_warning(summary, pending, now)
        if text is not None:
            kind = "lock"
        elif tracked:
            text = self._waiting_warning(ctx, summary, now)
            kind = "waiting" if text is not None else None
        if kind != self._warning_kind:
            if text is not None:
                logger.warning("%s", text)
            else:
                logger.info("Launch bot warning cleared")
            self._warning_kind = kind
        global_facts: dict[PartKey[Any], Fact[Any]] = {
            **result.global_facts,
            BOT_SUMMARY: replace(fact, value=replace(summary, warning=text)),
        }
        return replace(result, global_facts=global_facts)

    def _track_pickup(
        self,
        result: CycleResult,
        ctx: CycleContext,
        summary: BotSummary,
        now: datetime,
    ) -> bool:
        """Keep the first-seen time of every issue waiting for the bot.

        Waiting: an open issue of ``ctx.repos`` with a ``WORKFLOW_MAPPING``
        label, read after the run's label swaps, that the coordinator does not
        skip on purpose (ignore label, open native blocker). A run that
        started builds clears every time. The labels config is loaded only
        when such an issue exists; an unreadable one leaves the times as they
        are, so the run's result is never lost to it.

        Returns:
            ``False`` when the labels config could not be read: the waiting
            rule has nothing to go by this run.
        """
        if summary.started > 0:
            self._pickup_since = {}
            return True
        issues: dict[IssueKey, IssueData] = dict(ctx.snapshot.issues)
        issues.update(
            (key, fact.value)
            for key, fact in result.issues.items()
            if fact.value is not None
        )
        covered = repo_full_names(ctx.repos, ctx.registry)
        pickup = [
            (key, issue)
            for key, issue in _covered(issues, covered)
            if issue["state"] == "open"
            and any(label in WORKFLOW_MAPPING for label in issue["labels"])
        ]
        ignore: list[str] = []
        if pickup:
            try:
                ignore = get_ignore_label_names(
                    load_labels_config(get_labels_config_path())
                )
            except ValueError as exc:
                logger.debug("waiting rule skipped: labels config: %s", exc)
                return False
        self._pickup_since = {
            key: self._pickup_since.get(key, now)
            for key, issue in pickup
            if ignore_reason(issue, ignore) is None
        }
        return True

    def _lock_warning(
        self, summary: BotSummary, pending: bool, now: datetime
    ) -> str | None:
        """Return the lock warning: lock held ≥ ``LOCK_WARN_AFTER`` with work pending.

        Returns:
            The warning text, or None when the rule does not fire.
        """
        since = self._lock_since
        if (
            summary.kind != "lock_held"
            or not pending
            or since is None
            or now - since < LOCK_WARN_AFTER
        ):
            return None
        holder = summary.detail
        if summary.pid is not None:
            holder += f" (pid {summary.pid})"
        return (
            f"Launch bot has not dispatched since {since.astimezone():%H:%M}:"
            f" the dispatch lock is held by {holder}. The scheduled coordinator"
            " job dispatches meanwhile; disable it to let the hub dispatch."
        )

    def _waiting_warning(
        self, ctx: CycleContext, summary: BotSummary, now: datetime
    ) -> str | None:
        """Return the waiting warning: pickup issues waiting > ``WAITING_WARN_AFTER``.

        Fires only when the last run dispatched and started nothing while
        Jenkins reports idle executors and an empty queue.

        Returns:
            The warning text naming the waiting issues, or None.
        """
        if summary.kind != "dispatched" or summary.started > 0:
            return None
        executors = ctx.snapshot.global_facts.get(EXECUTORS)
        if (
            executors is None
            or executors.value is None
            or not executors_idle(executors.value.summary)
        ):
            return None
        waiting = sorted(
            key
            for key, since in self._pickup_since.items()
            if now - since > WAITING_WARN_AFTER
        )
        if not waiting:
            return None
        keys = ", ".join(f"{repo}#{number}" for repo, number in waiting)
        return (
            f"Launch bot started nothing for {keys} waiting > 10 min with nothing"
            f" running or queued (last run: {outcome_line(summary)[1]})"
        )

    def _update_backoff(self, result: CycleResult, now: datetime) -> None:
        """Back timer runs off after a lock-skipped run; reset on any other kind.

        Any other kind also ends the lock-skipped streak (``since``).
        """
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
            self._lock_since = None

    def _dispatch_once(self, ctx: CycleContext, now: datetime) -> CycleResult:
        """Dispatch once over the usable repos of ``ctx.repos`` (see ``run``).

        Every handled path logs its outcome line when it changed.

        Returns:
            The run's result.
        """  # noqa: DOC502 - re-raised from the dispatch call
        names, skipped = self._usable_repos(ctx.repos)
        records: list[DispatchRecord] = []
        rate_limit: GitHubRateLimitError | None = None
        issues: dict[IssueKey, Fact[IssueData]] = {}
        summary: BotSummary
        if not names:
            summary = BotSummary("no_repos")
        else:
            try:
                summary = self._dispatch_summary(ctx, names, records, now)
            except Exception as exc:  # pylint: disable=broad-exception-caught
                rate_limit = as_rate_limit(exc)
                if rate_limit is not None:
                    summary = BotSummary("rate_limited")
                elif isinstance(exc, (JenkinsError, DispatchLockError, ValueError)):
                    summary = BotSummary("failed", detail=str(exc))
                else:
                    raise
            finally:
                # The coordinator has patched its cache for every collected record.
                issues = _apply_records(records, ctx)
        summary = replace(summary, skipped=skipped)
        self._log_outcome(summary)
        return _result(summary, rate_limit, issues)

    def _dispatch_summary(
        self,
        ctx: CycleContext,
        names: list[RepoName],
        records: list[DispatchRecord],
        now: datetime,
    ) -> BotSummary:
        """Run the dispatch over ``names``; return its summary.

        A lock-skipped run starts the lock-skipped streak at ``now`` unless
        one is running.

        Returns:
            ``lock_held`` with the holder's owner and pid, or ``dispatched``.
        """  # noqa: DOC502 - errors of the dispatch call propagate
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
        if not outcome.lock_skipped:
            return _summary(outcome)
        holder = outcome.holder
        self._lock_since = self._lock_since or now
        return BotSummary(
            "lock_held",
            detail=holder.owner if holder else "unknown holder",
            pid=holder.pid if holder else None,
            since=self._lock_since,
        )

    def _usable_repos(
        self, repos: tuple[RepoName, ...]
    ) -> tuple[list[RepoName], tuple[tuple[str, str], ...]]:
        """Split ``repos`` by ``bot_config_problem``; warn once per (repo, message).

        ``cycle_repos`` has already left out the repos the user excluded, so
        every failing repo here counts as skipped.

        Returns:
            The usable repos, in the order of ``repos``, and
            ``(repo, message)`` of every failing one.
        """
        usable: list[RepoName] = []
        skipped: list[tuple[str, str]] = []
        for repo in repos:
            problem = bot_config_problem(repo)
            if problem is None:
                usable.append(repo)
                continue
            skipped.append((repo, problem.message))
            if (repo, problem.message) not in self._warned:
                self._warned.add((repo, problem.message))
                logger.warning("bot skips %s: %s", repo, problem.message)
        return usable, tuple(skipped)

    def _log_outcome(self, summary: BotSummary) -> None:
        """Log the run's ``outcome_line`` only when its text changed."""
        level, text = outcome_line(summary)
        if text != self._outcome:
            logger.log(level, text)
            self._outcome = text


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
