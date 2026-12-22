"""Epic mode's rules, computed from each snapshot: sub-issues, entries, done.

``candidates`` returns an epic's sub-issues in configured repos: the
``LinkIndex.epics`` children of an open epic, else the sub-issue refs of the
cached epic (a closed epic is no ``LinkIndex`` parent). They are one part of
the run set (``epic_run.run_set``), where the watch's entries come from. A
run-set member joins as an entry while ``is_member`` holds: open at one bot
(pickup / busy) or ``bots_follow_up`` label. The epic is done when it is
closed, or when every given key (the unheld members) is closed, at a merged
label, or gone from a successfully read cache.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

from mcp_coder.config.label_config import LabelCatalogue
from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.mcp_workspace_github import IssueData

from ..links import ref_key
from ..model import HubSnapshot, IssueKey, LinkIndex
from ..repos import RepoRegistry
from .labels import issue_status
from .state import newest

EntryState = tuple[tuple[str, ...], tuple[int, str] | None]
"""``(status labels, (newest build number, status) or None)`` of an entry."""

_MEMBER_CATEGORIES = frozenset({"bot_pickup", "bot_busy"})
_NO_FIELDS = (
    "; the issue cache has no sub_issues / parent fields "
    "(mcp-workspace older than #453?)"
)


def candidates(
    issues: Mapping[IssueKey, IssueData],
    links: LinkIndex,
    epic: IssueKey,
    registry: RepoRegistry,
) -> tuple[IssueKey, ...]:
    """Return the epic's sub-issues in configured repos, in link order.

    ``links.epics[epic]``, else the sub-issue refs of ``issues[epic]`` (a
    closed epic is not in ``LinkIndex``). Never the epic itself.
    """
    keys = links.epics.get(epic)
    if keys is None:
        issue = issues.get(epic)
        refs = (issue.get("sub_issues") or []) if issue is not None else []
        keys = tuple(
            ref_key(registry, ref["repo_full_name"], ref["number"]) for ref in refs
        )
    found = (
        key for key in keys if key != epic and registry.by_full_name(key[0]) is not None
    )
    return tuple(dict.fromkeys(found))


def is_member(snapshot: HubSnapshot, key: IssueKey, labels: LabelCatalogue) -> bool:
    """Return whether the cached issue is open at one bot or follow-up label."""
    issue = snapshot.issues.get(key)
    if issue is None or issue["state"] != "open":
        return False
    status = issue_status(issue)
    if len(status) != 1:
        return False
    info = labels.status(status[0])
    return info is not None and (
        info.category in _MEMBER_CATEGORIES or info.bots_follow_up
    )


def is_merged(issue: IssueData, labels: LabelCatalogue) -> bool:
    """Return whether the issue carries the merged status label."""
    return any(
        info is not None and info.internal_id == "merged"
        for info in map(labels.status, issue_status(issue))
    )


def epic_done(
    snapshot: HubSnapshot,
    epic: IssueKey,
    keys: Sequence[IssueKey],
    labels: LabelCatalogue,
    read: Callable[[IssueKey], bool],
) -> bool:
    """Return whether the epic is closed, or every key is finished.

    Args:
        snapshot: The hub snapshot.
        epic: The epic's key.
        keys: The run set's members not held in ``run.toml``.
        labels: The workflow labels.
        read: Whether the key's repo was read successfully; a key missing
            from the cache counts as gone only then.

    Returns:
        ``True`` for a closed epic, or for keys that are all closed,
        at a merged label, or gone from the cache; ``False`` without any.
    """
    issue = snapshot.issues.get(epic)
    if issue is not None and issue["state"] == "closed":
        return True
    if not keys:
        return False
    for key in keys:
        child = snapshot.issues.get(key)
        if child is None:
            if not read(key):
                return False
        elif child["state"] != "closed" and not is_merged(child, labels):
            return False
    return True


def entry_name(key: IssueKey, epic: IssueKey) -> str:
    """Return ``<n>`` for a child in the epic's repo, else ``owner/repo#<n>``."""
    if key[0] == epic[0]:
        return str(key[1])
    return f"{key[0]}#{key[1]}"


def entry_state(
    snapshot: HubSnapshot, key: IssueKey, builds: Sequence[BuildInfo]
) -> EntryState:
    """Return the entry's state: its cached status labels and newest build."""
    issue = snapshot.issues.get(key)
    labels = issue_status(issue) if issue is not None else ()
    top = newest(builds)
    return labels, (top.number, top.status) if top is not None else None


def no_candidates_note(number: int, epic: IssueData | None) -> str:
    """Return the ``note:`` text for an epic without sub-issues.

    It names a cache whose epic lacks the ``sub_issues`` and ``parent`` fields.
    """
    note = f"note: epic #{number}: no sub-issues found; watching on"
    if epic is None or ("sub_issues" not in epic and "parent" not in epic):
        note += _NO_FIELDS
    return note
