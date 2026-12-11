"""``pr_health``: read-only PR health of every active, open issue that is not a parent.

Parents (issues with sub-issues, ``snapshot.links.is_parent``) are skipped
because child PRs mention their epic. Runs G3's ``assess_pr`` in full mode and
stores the ``PrHealth`` under ``PR``. Read-only: never writes labels or
comments. A final result is re-assessed on every run (served from
mcp-workspace's cache slots); a non-final one (no PR yet, a failed lookup, CI
running, GitHub still computing) only once its ``next_due`` has passed. A key
in ``PollContext.forced`` that the run selects is re-assessed at once with
cached results bypassed: its branch-lookup entry is dropped and the PR caches
ignore the stored results of its known PR. The source returns a fact for every
selected key on every run because its results replace the previous run's facts.

Errors are isolated per issue and per repo; only ``GitHubRateLimitError``
escapes ``poll``, so the engine pauses.
"""

from __future__ import annotations

import dataclasses
import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from mcp_coder.config.label_config import (
    build_label_lookups,
    get_labels_config_path,
    load_labels_config,
)
from mcp_coder.mcp_workspace_github import (
    BranchLookupCache,
    CIResultsManager,
    IssueBranchManager,
    IssueData,
    PullRequestCache,
    PullRequestManager,
    RepoIdentifier,
    get_trusted_commenters,
    invalidate_branch_entry,
)
from mcp_coder.workflow_utils.rate_limit import raise_if_rate_limited
from mcp_coder.workflows.pr_health.assess import PrHealth, assess_pr

from ..memory import RowMemory
from ..model import Fact, IssueKey, PartKey
from ..rate_budget import utc_now
from ..repos import RepoRef
from ..results import MemoryUpdate, SourceResult
from ..settings import Settings
from .base import PollContext
from .issue_cache import SOURCE_NAME as ISSUE_CACHE

logger = logging.getLogger(__name__)

SOURCE_NAME = "pr_health"
PR: PartKey[PrHealth] = PartKey(SOURCE_NAME)
RECHECK = timedelta(minutes=2)
GRACE = timedelta(seconds=5)
"""Scheduler jitter: a run this close to ``next_due`` counts as due."""

PR_RANGE_IDS: frozenset[str] = frozenset(
    {
        "pr_created",
        "merge_conflict",
        "fixing_merge_conflict",
        "merge_conflict_failed",
        "pr_merge_conflict",
        "failing_ci",
        "fixing_ci",
        "ci_fix_failed",
        "pr_ci_failed",
        "pr_review_comments",
        "merge_failed",
    }
)
"""Internal ids of the status labels whose issues have (or had) a PR.

Gates the ``no PR: branch …`` why-line and the held rule; it does not select
the issues this source assesses.
"""

UnlinkedMode = Literal["mine", "all", "none"]
UNLINKED_KEY = "prs.unlinked"
"""Settings path of which open PRs without an issue row are listed."""
UNLINKED_MODES: tuple[UnlinkedMode, ...] = ("mine", "all", "none")


def unlinked_mode(settings: Settings) -> UnlinkedMode:
    """Return the saved mode; anything outside ``UNLINKED_MODES`` reads as ``"mine"``."""
    value = settings.get(UNLINKED_KEY)
    for mode in UNLINKED_MODES:
        if value == mode:
            return mode
    return "mine"


def is_final(health: PrHealth) -> bool:
    """Return whether ``health`` will not change until the PR or its CI changes.

    Not final: no PR, a failed lookup, CI running, no CI run yet, GitHub still
    computing the mergeable state, or alerts of a trusted author's PR that are
    not final yet.
    """
    if health.pr_number is None or health.lookup_error:
        return False
    if health.ci_running or health.ci_status == "none":
        return False
    if health.mergeable_state == "unknown":
        return False
    return not (health.author_trusted and health.alerts_final is False)


def is_assessed(
    key: IssueKey,
    issue: IssueData,
    active_keys: frozenset[IssueKey],
    parents: frozenset[IssueKey],
) -> bool:
    """Return whether the source assesses the issue: active, open, not a parent."""
    return key in active_keys and issue["state"] == "open" and key not in parents


def _pr_number_update(number: int) -> MemoryUpdate:
    """Return the memory update setting ``last_pr_number`` to ``number``."""

    def update(memory: RowMemory) -> RowMemory:
        return dataclasses.replace(memory, last_pr_number=number)

    return update


@dataclass(frozen=True)
class _Entry:
    """Last fact of one issue; ``next_due`` None = final, re-assess every run."""

    fact: Fact[PrHealth]
    next_due: datetime | None


class PrHealthSource:
    """Assesses the PR of every active, open issue that is not a parent."""

    name = SOURCE_NAME
    cost: Literal["github"] = "github"
    interval = RECHECK
    after: tuple[str, ...] = (ISSUE_CACHE,)

    def __init__(self, *, clock: Callable[[], datetime] = utc_now) -> None:
        self._clock = clock
        # A source never runs concurrently with itself, so no lock.
        self._memory: dict[IssueKey, _Entry] = {}

    def enabled(self, settings: Settings) -> bool:
        """Return ``True``; the active keys limit what is assessed."""
        del settings
        return True

    def poll(self, ctx: PollContext) -> SourceResult:
        """Assess the due PRs; serve the others from memory.

        Returns:
            A ``PR`` fact for every active, open issue that is not a parent,
            and a memory update setting ``last_pr_number`` for every fact
            whose value has a PR number. No other result clears it.

        Raises:
            GitHubRateLimitError: A GitHub call hit a rate limit.
        """  # noqa: DOC502 - raised via raise_if_rate_limited
        now = self._clock()
        names = build_label_lookups(load_labels_config(get_labels_config_path()))[
            "id_to_name"
        ]
        parents = ctx.snapshot.links.is_parent
        selected: dict[IssueKey, IssueData] = {}
        for key in sorted(ctx.active_keys):
            issue = ctx.snapshot.issues.get(key)
            if issue is not None and is_assessed(key, issue, ctx.active_keys, parents):
                selected[key] = issue
        for key in set(self._memory) - set(selected):
            del self._memory[key]
        facts: dict[IssueKey, Fact[PrHealth]] = {}
        due: dict[RepoRef, list[tuple[IssueKey, IssueData]]] = {}
        for key, issue in selected.items():
            entry = self._memory.get(key)
            if (
                key not in ctx.forced
                and entry
                and entry.next_due
                and now < entry.next_due - GRACE
            ):
                facts[key] = entry.fact
            elif (repo := ctx.repos.by_full_name(key[0])) is None:
                facts[key] = self._failed(key, "repo not configured", now)
            else:
                due.setdefault(repo, []).append((key, issue))
        if due:
            trusted = get_trusted_commenters()
            for repo, items in due.items():
                facts |= self._assess_repo(
                    repo, items, names, trusted, now, forced=ctx.forced
                )
        memory = {
            key: _pr_number_update(fact.value.pr_number)
            for key, fact in facts.items()
            if fact.value is not None and fact.value.pr_number is not None
        }
        return SourceResult(facts=facts, memory=memory)

    def _assess_repo(  # pylint: disable=too-many-arguments
        self,
        repo: RepoRef,
        items: list[tuple[IssueKey, IssueData]],
        names: dict[str, str],
        trusted: frozenset[str],
        now: datetime,
        *,
        forced: frozenset[IssueKey],
    ) -> dict[IssueKey, Fact[PrHealth]]:
        """Assess the due issues of one repo through run-scoped caches.

        The branch-lookup entries of the forced items are dropped and the PR
        cache ignores the stored results of their known PRs.

        Returns:
            One fact per item; every item errored when the caches cannot be
            set up.

        Raises:
            GitHubRateLimitError: A GitHub call hit a rate limit; the caches
                are saved first.
        """  # noqa: DOC502 - raised via raise_if_rate_limited
        try:
            forced_keys = [key for key, _ in items if key in forced]
            ident = RepoIdentifier.from_repo_url(repo.repo_url)
            url = ident.https_url
            for key in forced_keys:
                invalidate_branch_entry(ident, key[1])
            branch_cache = BranchLookupCache.load(IssueBranchManager(repo_url=url))
            pr_cache = PullRequestCache.load(
                PullRequestManager(repo_url=url),
                bypass_prs=self._known_prs(forced_keys),
            )
            ci_manager = CIResultsManager(repo_url=url)
        except Exception as exc:  # pylint: disable=broad-exception-caught  # isolated per repo
            raise_if_rate_limited(exc)
            logger.warning("PR health: skipping repo %s: %s", repo.name, exc)
            error = f"PR caches unavailable: {exc}"
            return {key: self._failed(key, error, now) for key, _ in items}
        facts: dict[IssueKey, Fact[PrHealth]] = {}
        try:
            for key, issue in items:
                try:
                    health = assess_pr(
                        issue,
                        branch_cache=branch_cache,
                        pr_cache=pr_cache,
                        ci_manager=ci_manager,
                        trusted=trusted,
                        review_label_name=names["pr_review_comments"],
                        created_label_name=names["pr_created"],
                        first_hit_only=False,
                        log_level=logging.INFO,
                    )
                except Exception as exc:  # pylint: disable=broad-exception-caught  # isolated per issue
                    raise_if_rate_limited(exc)
                    logger.warning(
                        "PR health: %s #%d failed: %s", repo.name, key[1], exc
                    )
                    facts[key] = self._failed(key, f"PR health failed: {exc}", now)
                else:
                    facts[key] = self._remember(key, health, now)
        finally:
            try:
                pr_cache.save()
            finally:
                branch_cache.save()
        return facts

    def _known_prs(self, keys: Iterable[IssueKey]) -> frozenset[int]:
        """Return the PR numbers the memory holds for ``keys``."""
        numbers: set[int] = set()
        for key in keys:
            entry = self._memory.get(key)
            value = entry.fact.value if entry else None
            if value is not None and value.pr_number is not None:
                numbers.add(value.pr_number)
        return frozenset(numbers)

    def _remember(
        self, key: IssueKey, health: PrHealth, now: datetime
    ) -> Fact[PrHealth]:
        """Store a fresh assessment; a non-final one is next due after ``RECHECK``.

        Returns:
            The fact; ``error`` names the failed lookups of a partial result.
        """
        error = (
            "PR lookup failed: " + ", ".join(health.lookup_error)
            if health.lookup_error
            else None
        )
        fact = Fact(health, now, error)
        next_due = None if is_final(health) else now + RECHECK
        self._memory[key] = _Entry(fact, next_due)
        return fact

    def _failed(self, key: IssueKey, error: str, now: datetime) -> Fact[PrHealth]:
        """Store a failure keeping the previous value; next due after ``RECHECK``.

        Returns:
            The previous value (``None`` without one) with ``error`` set.
        """
        prev = self._memory.get(key)
        fact: Fact[PrHealth] = Fact(prev.fact.value if prev else None, now, error)
        self._memory[key] = _Entry(fact, now + RECHECK)
        return fact
