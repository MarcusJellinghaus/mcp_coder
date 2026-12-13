"""Pinned and starred row selectors.

``pinned``: open issues carrying a pinned label. ``starred``: open issues
listed in ``hub.json`` under ``favourites.local`` on this machine, stored as
``"owner/repo#123"``. Both pick a row whatever its status or assignment;
``is_favourite`` covers both kinds. The selector names show in the Next
Action tooltip ("listed because: …").
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from mcp_coder.mcp_workspace_github import IssueData

from ..favourite_entries import (
    clean_local_favourites,
    local_favourite_keys,
    parse_stored,
)
from ..model import AssessContext, HubSnapshot, IssueKey, RowFacts, RowView
from ..repos import RepoRegistry
from .base import RowSelector

FAVOURITES = "pinned"
"""Selector name of the issues carrying a pinned label."""

LOCAL_FAVOURITES = "starred"
"""Selector name of the issues and PRs starred on this machine."""

FAVOURITE_SELECTORS: frozenset[str] = frozenset({FAVOURITES, LOCAL_FAVOURITES})
"""A row is pinned or starred when one of these is in ``row.selected_by``."""


def is_favourite(row: RowView) -> bool:
    """Return whether the pinned or the starred selector picked the row."""
    return any(name in FAVOURITE_SELECTORS for name in row.selected_by)


def is_local_favourite(row: RowView) -> bool:
    """Return whether the ``starred`` selector picked the row."""
    return LOCAL_FAVOURITES in row.selected_by


def format_key(key: IssueKey) -> str:
    """Return the stored form ``owner/repo#123`` of an issue key."""
    return f"{key[0]}#{key[1]}"


def toggle_local_favourite(old: object, key: IssueKey, on: bool) -> list[str]:
    """Return the cleaned list with ``key`` added at the end (``on``) or removed.

    Any existing spelling of ``key`` (compared casefolded) is dropped first, so
    an add never duplicates and stores the given spelling.
    """
    stored = format_key(key)
    folded = stored.casefold()
    entries = [e for e in clean_local_favourites(old) if e.casefold() != folded]
    return [*entries, stored] if on else entries


def prune_local_favourites(
    stored: Sequence[str],
    snapshot: HubSnapshot,
    registry: RepoRegistry,
    open_prs: Mapping[str, frozenset[int]] | None = None,
) -> list[str]:
    """Return the entries of ``stored`` to keep, order preserved.

    An entry is dropped only when its repo's data can be trusted — the repo is
    configured, shown (has a ``RepoState``), fetched (``last_fetched``) and
    without an error — its issue is closed or missing from
    ``snapshot.issues``, and it is no open PR either: ``open_prs`` (casefolded
    ``owner/repo`` → open PR numbers) holds a list for the repo that lacks the
    number. Without a list for the repo a PR cannot be told from a gone issue,
    so the entry is kept. Every other entry, malformed ones included, is kept.
    """
    lists = open_prs or {}
    kept: list[str] = []
    for entry in stored:
        parsed = parse_stored(entry)
        ref = registry.by_full_name(parsed[0]) if parsed is not None else None
        state = snapshot.repos.get(ref.name) if ref is not None else None
        if (
            parsed is None
            or ref is None
            or state is None
            or state.last_fetched is None
            or state.error
        ):
            kept.append(entry)
            continue
        number = parsed[1]
        issue = snapshot.issues.get((ref.full_name, number))
        numbers = lists.get(ref.full_name.casefold())
        if (
            (issue is not None and issue["state"] == "open")
            or numbers is None
            or number in numbers
        ):
            kept.append(entry)
    return kept


def select_favourites(
    issues: Mapping[IssueKey, IssueData],
    facts: Mapping[IssueKey, RowFacts],
    selected: Mapping[str, frozenset[IssueKey]],
    ctx: AssessContext,
) -> set[IssueKey]:
    """Pick the open cached issues with a pinned label, compared casefolded.

    Status, assignment and ignore labels do not matter; only the open-issue
    cache is read, nothing is fetched.

    Returns:
        The picked keys.
    """
    del facts, selected
    wanted = ctx.labels.favourite_labels
    if not wanted:
        return set()
    return {
        key
        for key, issue in issues.items()
        if issue["state"] == "open"
        and any(label.casefold() in wanted for label in issue["labels"])
    }


def select_local_favourites(
    issues: Mapping[IssueKey, IssueData],
    facts: Mapping[IssueKey, RowFacts],
    selected: Mapping[str, frozenset[IssueKey]],
    ctx: AssessContext,
) -> set[IssueKey]:
    """Pick the open cached issues listed under ``favourites.local``.

    Each entry's ``owner/repo`` is mapped to the registry's spelling; entries
    of unknown repos, uncached or closed issues are skipped. Status and
    assignment do not matter; nothing is fetched.

    Returns:
        The picked keys.
    """
    del facts, selected
    return {
        key
        for key in local_favourite_keys(ctx.settings, ctx.repos)
        if key in issues and issues[key]["state"] == "open"
    }


FAVOURITES_SELECTOR = RowSelector(
    FAVOURITES, 300, frozenset({"active", "groups", "all"}), select_favourites
)
LOCAL_FAVOURITES_SELECTOR = RowSelector(
    LOCAL_FAVOURITES,
    310,
    frozenset({"active", "groups", "all"}),
    select_local_favourites,
)
