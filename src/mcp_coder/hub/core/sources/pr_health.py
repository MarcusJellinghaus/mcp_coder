"""``pr_health``: read-only PR health of every displayed, open issue that is not a parent.

Displayed: an issue row of ``snapshot.scope_rows`` (``displayed_issue_keys``),
whatever selector or group view listed it, before Show toggles and column
filters. Parents (issues with sub-issues, ``snapshot.links.is_parent``) are
skipped because child PRs mention their epic. Runs G3's ``assess_pr`` in full
mode and stores the ``PrHealth`` under ``PR``. Read-only: never writes labels or
comments. A final result is re-assessed on every run (served from
mcp-workspace's cache slots); a non-final one (no PR yet, a failed lookup, CI
running, GitHub still computing) only once its ``next_due`` has passed:
``RECHECK`` later, or ``UNKNOWN_RECHECK`` later for the first
``UNKNOWN_RETRIES`` consecutive ``unknown`` mergeable states, whose earliest
due time ``wake_at()`` hands to the scheduler. A key
in ``PollContext.forced`` that the run selects is re-assessed at once with
cached results bypassed: its branch-lookup entry is dropped and the PR caches
ignore the stored results of its known PR. A forced key that is a remembered
PR row (e.g. after a hub merge) has its PR's stored results bypassed too, so
the open-PR list is read anew. Branch CI of an issue without a PR
is not bypassed: it is served from the cache until the branch's run marker
moves. The source returns a fact for every
selected key on every run because its results replace the previous run's facts.

``OPEN_PRS``: the open PRs of the shown repos that no selected issue claims
(``_Entry.last_pr``) and that ``prs.unlinked`` or a local favourite picks, with
their ``assess_open_pr`` health (throttled like issues) and closing references
(memoised per ``updated_at``), both kept in ``_pr_memory``. PR rows get the
handled watermark of ``prs.comments_handled``; a changed watermark makes the PR due.

Errors are isolated per issue, per PR and per repo; only
``GitHubRateLimitError`` escapes ``poll``, so the engine pauses.
"""

from __future__ import annotations

import dataclasses
import logging
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from mcp_coder.config.label_config import (
    build_label_lookups,
    get_labels_config_path,
    load_labels_config,
)
from mcp_coder.mcp_workspace_github import (
    BranchLookupCache,
    IssueBranchManager,
    IssueData,
    OpenPullRequest,
    PullRequestCache,
    PullRequestManager,
    RepoIdentifier,
    get_trusted_commenters,
    invalidate_branch_entry,
)
from mcp_coder.workflow_utils.rate_limit import raise_if_rate_limited
from mcp_coder.workflows.pr_health.assess import PrHealth, assess_open_pr, assess_pr

from ..favourite_entries import local_favourite_keys
from ..memory import RowMemory
from ..model import Fact, HubSnapshot, IssueKey, PartKey
from ..rate_budget import utc_now
from ..repos import RepoRef
from ..results import MemoryUpdate, SourceResult
from ..settings import Settings
from .base import PollContext
from .issue_cache import ME
from .issue_cache import SOURCE_NAME as ISSUE_CACHE
from .open_prs import (
    OPEN_PRS,
    UNLINKED_PRS,
    OpenPrs,
    PrRowData,
    branch_issue_numbers,
    closing_issue_numbers,
    comments_handled_at,
    is_mine,
    is_same_repo,
)
from .pr_health_rules import (
    GRACE,
    RECHECK,
    UNKNOWN_RETRIES,
    next_due_at,
    unchanged_since,
    watermark_changed,
)

__all__ = [
    "OPEN_PRS",
    "PR",
    "PR_RANGE_IDS",
    "SOURCE_NAME",
    "UNLINKED_KEY",
    "UNLINKED_MODES",
    "UNLINKED_PRS",
    "OpenPrs",
    "PrHealthSource",
    "PrRowData",
    "UnlinkedMode",
    "displayed_issue_keys",
    "is_assessed",
    "open_pr_numbers",
    "unlinked_mode",
]

logger = logging.getLogger(__name__)

SOURCE_NAME = "pr_health"
PR: PartKey[PrHealth] = PartKey(SOURCE_NAME)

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

_LOST_PR_LOOKUPS = frozenset({"branch", "pr"})
"""``lookup_error`` entries after which an issue keeps its last PR number."""


def unlinked_mode(settings: Settings) -> UnlinkedMode:
    """Return the saved mode; anything outside ``UNLINKED_MODES`` reads as ``"all"``."""
    value = settings.get(UNLINKED_KEY)
    for mode in UNLINKED_MODES:
        if value == mode:
            return mode
    return "all"


def open_pr_numbers(snapshot: HubSnapshot) -> Mapping[str, frozenset[int]]:
    """Return the ``open_numbers`` of the ``OPEN_PRS`` fact; ``{}`` without one."""
    fact = snapshot.global_facts.get(OPEN_PRS)
    if fact is None or fact.value is None:
        return {}
    value: OpenPrs = fact.value
    return value.open_numbers


def displayed_issue_keys(snapshot: HubSnapshot) -> frozenset[IssueKey]:
    """Return the keys of the issue rows the snapshot lists, before Show and column filters."""
    return frozenset(row.key for row in snapshot.scope_rows if row.kind == "issue")


def is_assessed(
    key: IssueKey,
    issue: IssueData,
    keys: frozenset[IssueKey],
    parents: frozenset[IssueKey],
) -> bool:
    """Return whether the source assesses the issue: displayed, open, not a parent."""
    return key in keys and issue["state"] == "open" and key not in parents


def _memory_update(pr_number: int | None, since: datetime | None) -> MemoryUpdate:
    """Return the update setting ``pr_unchanged_since`` and, with a number, ``last_pr_number``."""

    def update(memory: RowMemory) -> RowMemory:
        if pr_number is None:
            return dataclasses.replace(memory, pr_unchanged_since=since)
        return dataclasses.replace(
            memory, last_pr_number=pr_number, pr_unchanged_since=since
        )

    return update


@dataclass(frozen=True)
class _Entry:
    """Last fact and row PR number of one issue; ``next_due`` None = final.

    ``unknown_streak``: consecutive assessments with an ``unknown`` mergeable
    state. ``since``: when the value last changed (``unchanged_since``).
    """

    fact: Fact[PrHealth]
    next_due: datetime | None
    last_pr: int | None = None
    unknown_streak: int = 0
    since: datetime | None = None


@dataclass(frozen=True)
class _PrEntry:
    """Last row of one PR; ``closing`` holds for the PR's ``updated_at``.

    ``mine``: the PR was mine (``is_mine``) when the row was built.
    ``unknown_streak``, ``since``: as on ``_Entry`` (``since`` of ``row.health``).
    """

    row: PrRowData
    next_due: datetime | None
    updated_at: str | None
    closing: tuple[int, ...]
    mine: bool
    unknown_streak: int = 0
    since: datetime | None = None


@dataclass(frozen=True)
class _Run:  # pylint: disable=too-many-instance-attributes
    """Inputs shared by every repo of one poll."""

    ctx: PollContext
    now: datetime
    names: dict[str, str]
    trusted: frozenset[str]
    mode: UnlinkedMode
    me: str | None
    favourites: frozenset[IssueKey]
    selected: frozenset[IssueKey]


@dataclass(frozen=True)
class _Caches:
    """The run-scoped collaborators of one repo."""

    ident: RepoIdentifier
    pr_manager: PullRequestManager
    pr_cache: PullRequestCache
    branch_cache: BranchLookupCache | None


class PrHealthSource:
    """Assesses the PR of every displayed, open issue that is not a parent.

    ``keys`` replaces the displayed keys as candidates; ``select`` adds a per-poll condition.
    """

    name = SOURCE_NAME
    cost: Literal["github"] = "github"
    interval = RECHECK
    after: tuple[str, ...] = (ISSUE_CACHE,)

    def __init__(
        self,
        *,
        clock: Callable[[], datetime] = utc_now,
        keys: Callable[[], frozenset[IssueKey]] | None = None,
        select: Callable[[IssueKey, IssueData], bool] | None = None,
    ) -> None:
        self._clock = clock
        self._keys = keys
        self._select = select
        # A source never runs concurrently with itself, so no lock.
        self._memory: dict[IssueKey, _Entry] = {}
        self._pr_memory: dict[IssueKey, _PrEntry] = {}
        self._wake: datetime | None = None

    def wake_at(self) -> datetime | None:
        """Return when an ``unknown`` mergeable state is next due; ``None``: none.

        Computed at the end of the last ``poll``; the memory is not read here
        because the scheduler calls this from its own thread.
        """
        return self._wake

    def enabled(self, settings: Settings) -> bool:
        """Return ``True``; the displayed keys limit what is assessed."""
        del settings
        return True

    def poll(self, ctx: PollContext) -> SourceResult:
        """Assess the due PRs; serve the others from memory; collect the PR rows.

        Returns:
            A ``PR`` fact for every displayed, open issue that is not a parent,
            a memory update setting ``last_pr_number`` (no other result clears
            it) and ``pr_unchanged_since`` for every fact whose value has a PR
            number, one setting ``pr_unchanged_since`` for every PR row with a
            health, and the ``OPEN_PRS`` global fact.

        Raises:
            GitHubRateLimitError: A GitHub call hit a rate limit.
        """  # noqa: DOC502 - raised via raise_if_rate_limited
        now = self._clock()
        names = build_label_lookups(load_labels_config(get_labels_config_path()))[
            "id_to_name"
        ]
        parents = ctx.snapshot.links.is_parent
        keys = self._keys() if self._keys else displayed_issue_keys(ctx.snapshot)
        selected: dict[IssueKey, IssueData] = {}
        for key in sorted(keys):
            issue = ctx.snapshot.issues.get(key)
            if (
                issue is not None
                and is_assessed(key, issue, keys, parents)
                and (self._select is None or self._select(key, issue))
            ):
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
        me = getattr(ctx.snapshot.global_facts.get(ME), "value", None)
        me = me if isinstance(me, str) else None
        mode = unlinked_mode(ctx.settings)
        if mode == "mine" and not me:
            mode = "none"
        favourites = frozenset(local_favourite_keys(ctx.settings, ctx.repos))
        run = _Run(
            ctx, now, names, frozenset(), mode, me, favourites, frozenset(selected)
        )
        listed = {ref for ref in ctx.repos.refs if self._needs_list(ref, run)}
        work = [ref for ref in ctx.repos.refs if ref in due or ref in listed]
        rows: list[PrRowData] = []
        open_numbers: dict[str, frozenset[int]] = {}
        if work:
            run = dataclasses.replace(run, trusted=get_trusted_commenters())
            for repo in work:
                repo_facts, repo_rows, numbers = self._assess_repo(
                    repo, due.get(repo, []), run, list_prs=repo in listed
                )
                facts |= repo_facts
                rows.extend(repo_rows)
                if numbers is not None:
                    open_numbers[repo.full_name.casefold()] = numbers
        kept = {row.key for row in rows}
        self._pr_memory = {k: e for k, e in self._pr_memory.items() if k in kept}
        self._wake = self._unknown_wake(now)
        memory = {
            key: _memory_update(fact.value.pr_number, self._memory[key].since)
            for key, fact in facts.items()
            if fact.value is not None and fact.value.pr_number is not None
        }
        for row in rows:
            if row.health is not None:
                memory[row.key] = _memory_update(None, self._pr_memory[row.key].since)
        return SourceResult(
            facts=facts,
            memory=memory,
            global_facts={OPEN_PRS: Fact(OpenPrs(tuple(rows), open_numbers), now)},
        )

    def _needs_list(self, ref: RepoRef, run: _Run) -> bool:
        """Return whether a repo's open-PR list is fetched this run.

        Shown repos only: always unless the mode is ``none``; then only when
        a local favourite of the repo is not an open cached issue.
        """
        if not run.ctx.settings.get(f"repos.{ref.name}.show"):
            return False
        if run.mode != "none":
            return True
        issues = run.ctx.snapshot.issues
        return any(
            key[0] == ref.full_name
            and (key not in issues or issues[key]["state"] != "open")
            for key in run.favourites
        )

    def _assess_repo(
        self,
        repo: RepoRef,
        items: list[tuple[IssueKey, IssueData]],
        run: _Run,
        *,
        list_prs: bool,
    ) -> tuple[dict[IssueKey, Fact[PrHealth]], list[PrRowData], frozenset[int] | None]:
        """Assess the due issues and collect the PR rows of one repo.

        The branch-lookup entries of the forced items are dropped and the PR
        cache ignores the stored results of their known PRs. A failed list
        fetch keeps the repo's previous PR rows the current selection still
        picks, with ``error`` set.

        Returns:
            One fact per item (all errored when the caches cannot be set up),
            the repo's PR rows and its open PR numbers (None: list not fetched).

        Raises:
            GitHubRateLimitError: A GitHub call hit a rate limit; the caches
                are saved first.
        """  # noqa: DOC502 - raised via raise_if_rate_limited
        try:
            caches = self._load_caches(repo, items, run.ctx.forced)
        except Exception as exc:  # pylint: disable=broad-exception-caught  # isolated per repo
            raise_if_rate_limited(exc)
            logger.warning("PR health: skipping repo %s: %s", repo.name, exc)
            error = f"PR caches unavailable: {exc}"
            return (
                {key: self._failed(key, error, run.now) for key, _ in items},
                self._previous_rows(repo, run, error) if list_prs else [],
                None,
            )
        facts: dict[IssueKey, Fact[PrHealth]] = {}
        rows: list[PrRowData] = []
        numbers: frozenset[int] | None = None
        try:
            if caches.branch_cache is not None:
                facts = self._assess_issues(
                    repo, items, caches.branch_cache, caches, run
                )
            if list_prs:
                try:
                    rows, numbers = self._collect_prs(repo, caches, run)
                except Exception as exc:  # pylint: disable=broad-exception-caught  # isolated per repo
                    raise_if_rate_limited(exc)
                    logger.warning("PR health: open PRs of %s: %s", repo.name, exc)
                    rows = self._previous_rows(repo, run, f"PR list failed: {exc}")
        finally:
            try:
                caches.pr_cache.save()
            finally:
                if caches.branch_cache is not None:
                    caches.branch_cache.save()
        return facts, rows, numbers

    def _load_caches(
        self,
        repo: RepoRef,
        items: list[tuple[IssueKey, IssueData]],
        forced: frozenset[IssueKey],
    ) -> _Caches:
        """Return one repo's caches; the branch cache only when issues are due.

        The PR cache ignores the stored results of the known PRs of the forced
        issues and of the repo's forced PR rows (forced keys in ``_pr_memory``).
        """
        forced_keys = [key for key, _ in items if key in forced]
        ident = RepoIdentifier.from_repo_url(repo.repo_url)
        url = ident.https_url
        for key in forced_keys:
            invalidate_branch_entry(ident, key[1])
        pr_manager = PullRequestManager(repo_url=url)
        bypass_prs = self._known_prs(forced_keys) | self._forced_pr_rows(repo, forced)
        pr_cache = PullRequestCache.load(pr_manager, bypass_prs=bypass_prs)
        branch_cache = (
            BranchLookupCache.load(IssueBranchManager(repo_url=url)) if items else None
        )
        return _Caches(ident, pr_manager, pr_cache, branch_cache)

    def _assess_issues(
        self,
        repo: RepoRef,
        items: list[tuple[IssueKey, IssueData]],
        branch_cache: BranchLookupCache,
        caches: _Caches,
        run: _Run,
    ) -> dict[IssueKey, Fact[PrHealth]]:
        """Return the facts of one repo's due issues, each error isolated per issue."""
        facts: dict[IssueKey, Fact[PrHealth]] = {}
        for key, issue in items:
            try:
                health = assess_pr(
                    issue,
                    branch_cache=branch_cache,
                    pr_cache=caches.pr_cache,
                    trusted=run.trusted,
                    review_label_name=run.names["pr_review_comments"],
                    created_label_name=run.names["pr_created"],
                    first_hit_only=False,
                    log_level=logging.INFO,
                )
            except Exception as exc:  # pylint: disable=broad-exception-caught  # isolated per issue
                raise_if_rate_limited(exc)
                logger.warning("PR health: %s #%d failed: %s", repo.name, key[1], exc)
                facts[key] = self._failed(key, f"PR health failed: {exc}", run.now)
            else:
                facts[key] = self._remember(key, health, run.now)
        return facts

    def _collect_prs(
        self, repo: RepoRef, caches: _Caches, run: _Run
    ) -> tuple[list[PrRowData], frozenset[int]]:
        """Return the PR rows of one repo and all its open PR numbers.

        A PR whose number a selected issue of the repo holds (``last_pr``) is
        in that issue's row and skipped; the others are collected when the
        setting picks them or they are local favourites.

        Raises:
            GitHubRateLimitError: A GitHub call hit a rate limit.
        """  # noqa: DOC502 - raised by the cache / via raise_if_rate_limited
        prs = caches.pr_cache.open_prs()
        in_rows = self._in_rows(repo, run)
        rows: list[PrRowData] = []
        for pr in sorted(prs, key=lambda p: p["number"]):
            number = pr["number"]
            key = (repo.full_name, number)
            picked = run.mode == "all" or (run.mode == "mine" and is_mine(pr, run.me))
            if number in in_rows or not (picked or key in run.favourites):
                continue
            selected_by = (UNLINKED_PRS,) if picked else ()
            rows.append(self._pr_row(repo, key, pr, selected_by, caches, run))
        return rows, frozenset(pr["number"] for pr in prs)

    def _pr_row(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self,
        repo: RepoRef,
        key: IssueKey,
        pr: OpenPullRequest,
        selected_by: tuple[str, ...],
        caches: _Caches,
        run: _Run,
    ) -> PrRowData:
        """Return one PR row, assessing the PR when due; it is remembered."""
        entry = self._pr_memory.get(key)
        health, error, next_due, streak = self._pr_health(key, pr, entry, caches, run)
        updated_at = pr["updated_at"]
        if entry is not None and entry.updated_at == updated_at:
            closing = entry.closing
        else:
            try:
                closing = closing_issue_numbers(caches.pr_manager, key[1])
            except Exception as exc:  # pylint: disable=broad-exception-caught  # isolated per PR
                raise_if_rate_limited(exc)
                logger.warning("PR health: %s PR #%d refs: %s", repo.name, key[1], exc)
                closing = entry.closing if entry is not None else ()
                updated_at = None
        issues = run.ctx.snapshot.issues
        named = branch_issue_numbers(pr["head_branch"]) | set(closing)
        for_issues = tuple(sorted(n for n in named if (repo.full_name, n) in issues))
        row = PrRowData(
            key=key,
            title=pr.get("title") or "",
            url=pr.get("html_url") or f"{caches.ident.https_url}/pull/{key[1]}",
            author=pr["user"],
            assignees=tuple(pr.get("assignees", [])),
            draft=pr["draft"],
            head_branch=pr["head_branch"],
            selected_by=selected_by,
            for_issues=for_issues,
            health=health,
            error=error,
            same_repo=is_same_repo(pr, caches.ident.owner),
            requested_reviewers=tuple(pr.get("requested_reviewers", [])),
        )
        since = unchanged_since(
            entry.row.health if entry else None,
            entry.since if entry else None,
            health,
            run.now,
        )
        self._pr_memory[key] = _PrEntry(
            row, next_due, updated_at, closing, is_mine(pr, run.me), streak, since
        )
        return row

    def _pr_health(
        self,
        key: IssueKey,
        pr: OpenPullRequest,
        entry: _PrEntry | None,
        caches: _Caches,
        run: _Run,
    ) -> tuple[PrHealth | None, str | None, datetime | None, int]:
        """Return ``(health, error, next_due, unknown streak)`` of one PR.

        Served from memory while not due and the handled watermark is unchanged;
        a failure resets the streak.
        """
        handled = comments_handled_at(run.ctx.settings, key)
        if (
            entry is not None
            and key not in run.ctx.forced
            and entry.next_due
            and run.now < entry.next_due - GRACE
            and not watermark_changed(entry.row.health, handled)
        ):
            return (
                entry.row.health,
                entry.row.error,
                entry.next_due,
                entry.unknown_streak,
            )
        try:
            health = assess_open_pr(
                pr,
                pr_cache=caches.pr_cache,
                trusted=run.trusted,
                handled_at=handled,
                log_level=logging.INFO,
            )
        except Exception as exc:  # pylint: disable=broad-exception-caught  # isolated per PR
            raise_if_rate_limited(exc)
            logger.warning("PR health: PR #%d of %s failed: %s", key[1], key[0], exc)
            previous = entry.row.health if entry is not None else None
            return previous, f"PR health failed: {exc}", run.now + RECHECK, 0
        error = (
            "PR lookup failed: " + ", ".join(health.lookup_error)
            if health.lookup_error
            else None
        )
        next_due, streak = next_due_at(
            health, run.now, entry.unknown_streak if entry is not None else 0
        )
        return health, error, next_due, streak

    def _in_rows(self, repo: RepoRef, run: _Run) -> set[int]:
        """Return the PR numbers the selected issues of a repo hold (``last_pr``)."""
        folded = repo.full_name.casefold()
        return {
            entry.last_pr
            for key in run.selected
            if key[0].casefold() == folded
            and (entry := self._memory.get(key)) is not None
            and entry.last_pr is not None
        }

    def _previous_rows(self, repo: RepoRef, run: _Run, error: str) -> list[PrRowData]:
        """Return the remembered PR rows of a repo still listed, each with ``error`` set.

        The selection of ``_collect_prs`` is applied again: a row whose PR a
        selected issue now holds, or that neither the current mode nor a local
        favourite picks, is dropped; ``selected_by`` follows the current mode.
        """
        folded = repo.full_name.casefold()
        in_rows = self._in_rows(repo, run)
        rows: list[PrRowData] = []
        for key, entry in sorted(self._pr_memory.items(), key=lambda i: i[0][1]):
            if key[0].casefold() != folded or key[1] in in_rows:
                continue
            picked = run.mode == "all" or (run.mode == "mine" and entry.mine)
            if not (picked or key in run.favourites):
                continue
            selected_by = (UNLINKED_PRS,) if picked else ()
            rows.append(
                dataclasses.replace(entry.row, selected_by=selected_by, error=error)
            )
        return rows

    def _known_prs(self, keys: Iterable[IssueKey]) -> frozenset[int]:
        """Return the PR numbers the memory holds for ``keys``."""
        numbers: set[int] = set()
        for key in keys:
            entry = self._memory.get(key)
            value = entry.fact.value if entry else None
            if value is not None and value.pr_number is not None:
                numbers.add(value.pr_number)
        return frozenset(numbers)

    def _forced_pr_rows(
        self, repo: RepoRef, forced: frozenset[IssueKey]
    ) -> frozenset[int]:
        """Return the numbers of the repo's forced keys that are remembered PR rows."""
        folded = repo.full_name.casefold()
        return frozenset(
            key[1]
            for key in forced
            if key[0].casefold() == folded and key in self._pr_memory
        )

    def _remember(
        self, key: IssueKey, health: PrHealth, now: datetime
    ) -> Fact[PrHealth]:
        """Store a fresh assessment, next due as ``next_due_at`` says.

        ``last_pr`` becomes the PR number; without one it is kept after a
        failed branch or PR lookup and cleared otherwise.

        Returns:
            The fact; ``error`` names the failed lookups of a partial result.
        """
        error = (
            "PR lookup failed: " + ", ".join(health.lookup_error)
            if health.lookup_error
            else None
        )
        fact = Fact(health, now, error)
        prev = self._memory.get(key)
        next_due, streak = next_due_at(health, now, prev.unknown_streak if prev else 0)
        last_pr = health.pr_number
        if last_pr is None and _LOST_PR_LOOKUPS.intersection(health.lookup_error):
            last_pr = prev.last_pr if prev else None
        since = unchanged_since(
            prev.fact.value if prev else None,
            prev.since if prev else None,
            health,
            now,
        )
        self._memory[key] = _Entry(fact, next_due, last_pr, streak, since)
        return fact

    def _failed(self, key: IssueKey, error: str, now: datetime) -> Fact[PrHealth]:
        """Store a failure keeping the previous value, ``last_pr`` and ``since``; due after ``RECHECK``.

        The ``unknown`` streak is reset.

        Returns:
            The previous value (``None`` without one) with ``error`` set.
        """
        prev = self._memory.get(key)
        fact: Fact[PrHealth] = Fact(prev.fact.value if prev else None, now, error)
        self._memory[key] = _Entry(
            fact,
            now + RECHECK,
            prev.last_pr if prev else None,
            unknown_streak=0,
            since=prev.since if prev else None,
        )
        return fact

    def _unknown_wake(self, now: datetime) -> datetime | None:
        """Return the earliest future ``next_due`` of an ``unknown`` re-checked fast.

        Issue and PR entries count while their streak is within
        ``UNKNOWN_RETRIES``; ``None`` when there is none. A ``next_due`` not
        after ``now`` is skipped: such an entry was not re-assessed this run
        (a PR row kept from memory after a failed list or cache setup), and
        a past wake would make the source due at every scheduler gap.
        """
        entries: list[_Entry | _PrEntry] = [
            *self._memory.values(),
            *self._pr_memory.values(),
        ]
        dues = [
            entry.next_due
            for entry in entries
            if entry.next_due is not None
            and entry.next_due > now
            and 1 <= entry.unknown_streak <= UNKNOWN_RETRIES
        ]
        return min(dues, default=None)
