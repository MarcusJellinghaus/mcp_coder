"""Favourite row selectors.

``favourites``: open issues carrying a favourite label. ``local_favourites``:
open issues listed in ``hub.json`` under ``favourites.local`` on this machine,
stored as ``"owner/repo#123"``. Both pick a row whatever its status or
assignment; ``is_favourite`` covers both kinds.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from mcp_coder.mcp_workspace_github import IssueData

from ..model import AssessContext, HubSnapshot, IssueKey, RowFacts, RowView
from ..repos import RepoRegistry
from .base import RowSelector

FAVOURITES = "favourites"
"""Selector name of the label favourites."""

LOCAL_FAVOURITES = "local_favourites"
"""Selector name of the favourites listed on this machine."""

LOCAL_FAVOURITES_KEY = "favourites.local"
"""Settings path of the local favourites list."""

FAVOURITE_SELECTORS: frozenset[str] = frozenset({FAVOURITES, LOCAL_FAVOURITES})
"""A row is a favourite when one of these is in ``row.selected_by``."""


def is_favourite(row: RowView) -> bool:
    """Return whether a favourite selector (label or local) picked the row."""
    return any(name in FAVOURITE_SELECTORS for name in row.selected_by)


def is_local_favourite(row: RowView) -> bool:
    """Return whether the ``local_favourites`` selector picked the row."""
    return LOCAL_FAVOURITES in row.selected_by


def format_key(key: IssueKey) -> str:
    """Return the stored form ``owner/repo#123`` of an issue key."""
    return f"{key[0]}#{key[1]}"


def parse_stored(entry: str) -> IssueKey | None:
    """Return the key of a stored ``owner/repo#123`` entry; ``None`` if malformed.

    Valid: exactly one ``/`` with non-empty owner and repo, and a positive
    decimal issue number after the last ``#``.
    """
    repo, sep, num = entry.rpartition("#")
    if not sep or not num.isdecimal() or int(num) <= 0:
        return None
    parts = repo.split("/")
    if len(parts) != 2 or not all(parts):
        return None
    return (repo, int(num))


def clean_local_favourites(raw: object) -> list[str]:
    """Return the valid stored entries of ``raw``, first spelling of each kept.

    Anything but a list or tuple reads as empty; non-strings, malformed entries
    and casefolded duplicates are dropped; the order is kept.
    """
    if not isinstance(raw, (list, tuple)):
        return []
    seen: set[str] = set()
    cleaned: list[str] = []
    for entry in raw:
        if not isinstance(entry, str) or parse_stored(entry) is None:
            continue
        folded = entry.casefold()
        if folded in seen:
            continue
        seen.add(folded)
        cleaned.append(entry)
    return cleaned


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
    stored: Sequence[str], snapshot: HubSnapshot, registry: RepoRegistry
) -> list[str]:
    """Return the entries of ``stored`` to keep, order preserved.

    An entry is dropped only when its repo's data can be trusted — the repo is
    configured, shown (has a ``RepoState``), fetched (``last_fetched``) and
    without an error — and its issue is closed or missing from
    ``snapshot.issues``. Every other entry, malformed ones included, is kept.
    """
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
        issue = snapshot.issues.get((ref.full_name, parsed[1]))
        if issue is not None and issue["state"] == "open":
            kept.append(entry)
    return kept


def select_favourites(
    issues: Mapping[IssueKey, IssueData],
    facts: Mapping[IssueKey, RowFacts],
    selected: Mapping[str, frozenset[IssueKey]],
    ctx: AssessContext,
) -> set[IssueKey]:
    """Pick the open cached issues with a favourite label, compared casefolded.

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
    picked: set[IssueKey] = set()
    for entry in clean_local_favourites(ctx.settings.get(LOCAL_FAVOURITES_KEY, [])):
        parsed = parse_stored(entry)
        if parsed is None:
            continue
        key = ctx.repos.canonical_key(*parsed)
        if key is not None and key in issues and issues[key]["state"] == "open":
            picked.add(key)
    return picked


FAVOURITES_SELECTOR = RowSelector(
    FAVOURITES, 300, frozenset({"active", "groups", "all"}), select_favourites
)
LOCAL_FAVOURITES_SELECTOR = RowSelector(
    LOCAL_FAVOURITES,
    310,
    frozenset({"active", "groups", "all"}),
    select_local_favourites,
)
