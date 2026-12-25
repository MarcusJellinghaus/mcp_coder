"""``issue_cache`` source: reads the shared issue cache and the launch preview.

Writes the shared issue cache through ``build_cached_issues_by_repo``; the
``refresh_issue`` action and the ``build_refresh`` source write single entries
too (``refresh_issue_in_cache``). The Launch bot cycle also patches that cache
(dispatch and park labels, written by the coordinator). A rate limit raised
anywhere in ``poll`` propagates, so the engine pauses; caches already written
for earlier repos are picked up by the next run.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from mcp_coder.mcp_workspace_github import (
    IssueData,
    RepoIdentifier,
    get_authenticated_username,
    get_issue_cache_last_checked,
)
from mcp_coder.workflow_utils.rate_limit import raise_if_rate_limited
from mcp_coder.workflows.vscodeclaude.issue_cache import build_cached_issues_by_repo
from mcp_coder.workflows.vscodeclaude.issues import (
    build_eligible_issues_with_branch_check,
    find_untrusted_launch_keys,
)
from mcp_coder.workflows.vscodeclaude.sessions import load_sessions_strict
from mcp_coder.workflows.vscodeclaude.types import VSCodeClaudeSession

from ..model import Fact, HubSnapshot, IssueKey, PartKey, RepoName
from ..results import SourceResult
from ..settings import Settings
from .base import PollContext

SOURCE_NAME = "issue_cache"
SESSIONS_SOURCE = "sessions"


@dataclass(frozen=True)
class LaunchPreview:
    """Launchable issues, as the pre-assess pass and ``next_action`` read them.

    ``next_action`` reads it for rows whose session folder is gone, so
    ``eligible`` may include issues that still have a session record.
    """

    eligible: tuple[tuple[str, IssueData], ...] = ()
    needs_branch: frozenset[IssueKey] = frozenset()
    untrusted: frozenset[IssueKey] = frozenset()


LAUNCH_PREVIEW: PartKey[LaunchPreview] = PartKey("launch_preview")
ME: PartKey[str] = PartKey("me")


def _read_sessions() -> tuple[list[VSCodeClaudeSession], bool]:
    """Return the sessions and whether the sessions file could be read."""
    try:
        return list(load_sessions_strict()["sessions"]), True
    except (OSError, ValueError):
        return [], False


def _username() -> str | None:
    """Return the authenticated GitHub login; ``None`` when it is unknown.

    Raises:
        GitHubRateLimitError: The lookup hit a rate limit.
    """  # noqa: DOC502 - raised via raise_if_rate_limited
    try:
        return get_authenticated_username()
    except ValueError as exc:
        raise_if_rate_limited(exc)
        return None


def _sessions_in_error(snapshot: HubSnapshot) -> bool:
    """Return whether the ``sessions`` source's last run failed."""
    state = snapshot.sources.get(SESSIONS_SOURCE)
    return state is not None and state.last_error is not None


def _shown_closed_or_active(ctx: PollContext, wanted: str) -> list[int]:
    """Return the numbers of the repo's scope rows that are active or closed.

    A full refresh lists open issues only, so these are passed as
    ``additional_issues`` to keep kept closed rows and active issues that
    just closed. Open context rows are left out: they come back anyway.

    Args:
        ctx: The poll context; its last snapshot and active keys are read.
        wanted: The repo full name, casefolded.
    """
    numbers: list[int] = []
    for row in ctx.snapshot.scope_rows:
        key = row.key
        if key[0].casefold() != wanted:
            continue
        issue = ctx.snapshot.issues.get(key)
        closed = issue is not None and issue["state"] == "closed"
        if key in ctx.active_keys or closed:
            numbers.append(key[1])
    return numbers


def _watched_numbers(
    watched: frozenset[IssueKey], wanted: str, listed: list[int]
) -> list[int]:
    """Return the watched numbers of the repo that are not in ``listed`` yet.

    Args:
        watched: The watched keys.
        wanted: The repo full name, casefolded.
        listed: The numbers already passed as extra issues.
    """
    return [
        number
        for repo, number in sorted(watched)
        if repo.casefold() == wanted and number not in listed
    ]


class IssueCacheSource:
    """Refreshes the issue cache of every shown repo, one repo per G2 call.

    ``keys`` returns the watched keys and is read on every poll; their
    numbers are fetched even when closed, so a closed watched issue survives
    a full refresh. ``None`` watches nothing. ``launch_preview=False`` skips
    the ``LAUNCH_PREVIEW`` fact.
    """

    name = SOURCE_NAME
    cost: Literal["github"] = "github"
    interval = timedelta(seconds=70)
    # Not 60 s: mcp-workspace skips a repo fetched within
    # DUPLICATE_PROTECTION_SECONDS (60, inclusive), and sources run
    # start-to-start, so 60 s would refresh a repo only about every 2 min.
    after: tuple[str, ...] = ()

    def __init__(
        self,
        *,
        keys: Callable[[], frozenset[IssueKey]] | None = None,
        launch_preview: bool = True,
    ) -> None:
        """Store the watched-keys callable and the launch preview switch."""
        self._keys = keys
        self._launch_preview = launch_preview

    def enabled(self, settings: Settings) -> bool:
        """Return ``True``; the Show setting is applied per repo in ``poll``."""
        del settings
        return True

    def poll(self, ctx: PollContext) -> SourceResult:  # pylint: disable=too-many-locals
        """Refresh the cache of every shown repo; build the launch preview.

        The watched numbers of each shown repo are fetched as extra issues,
        next to its active and closed scope rows.

        Returns:
            Issues keyed in the registry's spelling, read at the repo's
            ``last_checked``; ``repo_errors`` for repos without a cache; ``ME``
            and (when the preview is on, the sessions are readable and the
            ``sessions`` source is not in error) ``LAUNCH_PREVIEW``.
        """
        watched = self._keys() if self._keys is not None else frozenset()
        shown = [
            ref for ref in ctx.repos.refs if ctx.settings.get(f"repos.{ref.name}.show")
        ]
        sessions, sessions_ok = _read_sessions()
        me = _username()
        now = datetime.now(UTC)
        issues: dict[IssueKey, Fact[IssueData]] = {}
        repo_fetched: dict[RepoName, datetime] = {}
        repo_errors: dict[RepoName, str] = {}
        cached_ok: dict[str, dict[int, IssueData]] = {}
        for ref in shown:
            wanted = ref.full_name.casefold()
            numbers = _shown_closed_or_active(ctx, wanted)
            numbers += _watched_numbers(watched, wanted, numbers)
            cached, failed = build_cached_issues_by_repo(
                [ref.name],
                sessions if sessions_ok else None,
                force_refresh=ctx.full,
                extra_issues={ref.full_name: numbers} if numbers else None,
            )
            hit = next(
                (value for key, value in cached.items() if key.casefold() == wanted),
                None,
            )
            if hit is not None:
                read_at = (
                    get_issue_cache_last_checked(
                        RepoIdentifier.from_full_name(ref.full_name)
                    )
                    or now
                )
                for number, issue in hit.items():
                    issues[(ref.full_name, number)] = Fact(issue, read_at)
                repo_fetched[ref.name] = read_at
                cached_ok[ref.full_name] = hit
            elif any(name.casefold() == wanted for name in failed):
                repo_errors[ref.name] = "issue cache build failed"
            else:
                repo_errors[ref.name] = "repo config could not be loaded"
        global_facts: dict[PartKey[Any], Fact[Any]] = {ME: Fact(me, now)}
        if (
            self._launch_preview
            and sessions_ok
            and not _sessions_in_error(ctx.snapshot)
        ):
            eligible, needs_branch = build_eligible_issues_with_branch_check(
                [ref.name for ref in shown if ref.full_name in cached_ok], cached_ok
            )
            untrusted = find_untrusted_launch_keys(
                eligible, sessions, needs_branch, repo_filter=None
            )
            global_facts[LAUNCH_PREVIEW] = Fact(
                LaunchPreview(
                    tuple(eligible), frozenset(needs_branch), frozenset(untrusted)
                ),
                now,
            )
        return SourceResult(
            issues=issues,
            repo_fetched=repo_fetched,
            repo_errors=repo_errors,
            global_facts=global_facts,
        )
