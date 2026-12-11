"""Stored ``favourites.local`` entries: parsing, cleaning and canonical keys.

Imports nothing from the hub at runtime, so any hub module can use it
without loading the ``rows`` package (which pulls in ``assess`` and, through
it, ``sources.pr_health``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .model import IssueKey
    from .repos import RepoRegistry
    from .settings import Settings

LOCAL_FAVOURITES_KEY = "favourites.local"
"""Settings path of the local favourites list."""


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


def local_favourite_keys(settings: Settings, repos: RepoRegistry) -> set[IssueKey]:
    """Return the canonical keys of the valid ``favourites.local`` entries.

    Each entry's ``owner/repo`` is mapped to the registry's spelling; entries
    of repos that are not configured are skipped.
    """
    keys: set[IssueKey] = set()
    for entry in clean_local_favourites(settings.get(LOCAL_FAVOURITES_KEY, [])):
        parsed = parse_stored(entry)
        key = repos.canonical_key(*parsed) if parsed is not None else None
        if key is not None:
            keys.add(key)
    return keys
