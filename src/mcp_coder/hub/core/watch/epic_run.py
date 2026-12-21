"""The epic run's rules, pure: run set, outside blockers, decisions, status rows.

Contract: ``docs/hub/watch-contract.md``.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from mcp_coder.mcp_workspace_github import IssueData

from ..labels import LabelCatalogue
from ..links import ref_key
from ..model import IssueKey, LinkIndex
from ..repos import RepoRegistry
from .epic import candidates, entry_name

CHILDREN_HEADING = "## Children in other repos"
UNWATCHED_REPO = "repo without a [coordinator.repos.*] section"
EPIC_REASON = "an epic"

_HEADING = re.compile(r"^#{1,6}\s")
_REF = re.compile(r"(?<![\w./-])([\w.-]+/[\w.-]+)#(\d+)\b")


def body_children(body: str) -> list[tuple[str, int]]:
    """Return the ``owner/repo#N`` refs under the ``## Children in other repos`` heading.

    The section ends at the next heading line; refs elsewhere (e.g. under
    ``## Related``) and bare ``#N`` refs are ignored.
    """
    found: list[tuple[str, int]] = []
    inside = False
    for line in body.splitlines():
        text = line.strip()
        if _HEADING.match(text):
            inside = text.casefold() == CHILDREN_HEADING.casefold()
            continue
        if inside:
            found.extend((repo, int(number)) for repo, number in _REF.findall(text))
    return found


@dataclass(frozen=True)
class Outside:
    """An open blocker of the run that is no member.

    ``reason`` is ``""`` when it may be offered, else ``"an epic"``,
    ``"sub-issue of <entry>"`` or the unwatched-repo reason. ``direct``: it
    blocks a member (only those may raise ``outside-blocker``). ``known``: the
    reason is settled, the issue is cached or its repo has no section;
    ``False`` for a configured repo's issue not cached yet.
    """

    key: IssueKey
    blocks: IssueKey
    reason: str
    direct: bool
    known: bool


@dataclass(frozen=True)
class RunSet:
    """The run's members, outside blockers and children in unwatched repos.

    ``members``: sub-issues (link order), body children, ``added``; never the
    epic. ``outside``: discovery order. ``unwatched_children``: body children
    in repos without a ``[coordinator.repos.*]`` section.
    """

    members: tuple[IssueKey, ...]
    outside: tuple[Outside, ...]
    unwatched_children: tuple[IssueKey, ...]

    def scope(self, registry: RepoRegistry) -> frozenset[IssueKey]:
        """Return the members and the outside blockers of configured repos."""
        configured = (
            item.key
            for item in self.outside
            if registry.by_full_name(item.key[0]) is not None
        )
        return frozenset((*self.members, *configured))


def _is_epic(issue: IssueData, labels: LabelCatalogue) -> bool:
    """Return whether the issue carries an ignore label flagged ``epic``."""
    for name in issue["labels"]:
        spec = labels.ignore_specs.get(name.lower())
        if spec is not None and spec.epic:
            return True
    return False


def _reason(
    key: IssueKey,
    epic: IssueKey,
    issues: Mapping[IssueKey, IssueData],
    registry: RepoRegistry,
    labels: LabelCatalogue,
) -> tuple[str, bool]:
    """Return ``(reason, known)`` of an outside blocker."""
    if registry.by_full_name(key[0]) is None:
        return UNWATCHED_REPO, True
    issue = issues.get(key)
    if issue is None:
        return "", False
    if _is_epic(issue, labels):
        return EPIC_REASON, True
    parent = issue.get("parent")
    if parent:
        parent_key = ref_key(registry, parent["repo"], parent["number"])
        if parent_key != epic:
            return f"sub-issue of {entry_name(parent_key, epic)}", True
    return "", True


def run_set(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    epic: IssueKey,
    issues: Mapping[IssueKey, IssueData],
    links: LinkIndex,
    added: Sequence[IssueKey],
    registry: RepoRegistry,
    labels: LabelCatalogue,
) -> RunSet:
    """Return the run set of the epic: members, outside blockers, unwatched children.

    Outside blockers are followed transitively through watched-only issues
    that are cached in configured repos; blockers of those are ``direct=False``.
    """
    epic_issue = issues.get(epic)
    body = (epic_issue.get("body") or "") if epic_issue is not None else ""
    children: list[IssueKey] = []
    unwatched: list[IssueKey] = []
    for repo, number in body_children(body):
        key = registry.canonical_key(repo, number)
        if key is None:
            unwatched.append((repo, number))
        else:
            children.append(key)
    extra = (registry.canonical_key(repo, number) for repo, number in added)
    found = [
        *candidates(issues, links, epic, registry),
        *children,
        *(key for key in extra if key is not None),
    ]
    members = tuple(dict.fromkeys(key for key in found if key != epic))
    member_set = frozenset(members)
    queue = list(members)
    seen = {*members, epic}
    outside: list[Outside] = []
    for key in queue:
        for blocker in links.open_blockers.get(key, ()):
            if blocker in seen:
                continue
            seen.add(blocker)
            reason, known = _reason(blocker, epic, issues, registry, labels)
            outside.append(Outside(blocker, key, reason, key in member_set, known))
            if registry.by_full_name(blocker[0]) is not None and blocker in issues:
                queue.append(blocker)
    return RunSet(members, tuple(outside), tuple(dict.fromkeys(unwatched)))
