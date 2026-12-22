"""The epic run's rules, pure: run set, outside blockers, decisions, status rows.

Contract: ``docs/hub/watch-contract.md``.
"""

from __future__ import annotations

import re
from collections import deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from mcp_coder.config.label_config import LabelCatalogue
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflow_utils.work_order import rank_work, unit_weight

from ..assess.pr_cell import PrCell, shown_flags
from ..links import ref_key
from ..links_work_order import work_graph
from ..model import IssueKey, LinkIndex
from ..repos import RepoRegistry
from .epic import candidates, entry_name, is_merged
from .labels import issue_status
from .run_state import RunConfig

CHILDREN_HEADING = "## Children in other repos"
UNWATCHED_REPO = "repo without a [coordinator.repos.*] section"
EPIC_REASON = "an epic"

OUTSIDE_BLOCKER = "outside-blocker"
_BOT_CATEGORIES = frozenset({"bot_pickup", "bot_busy"})
_COLUMNS = ("#", "entry", "status", "blockers", "PR", "rank", "next", "notes")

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
    queue = deque(members)
    seen = {*members, epic}
    outside: list[Outside] = []
    while queue:
        key = queue.popleft()
        for blocker in links.open_blockers.get(key, ()):
            if blocker in seen:
                continue
            seen.add(blocker)
            reason, known = _reason(blocker, epic, issues, registry, labels)
            outside.append(Outside(blocker, key, reason, key in member_set, known))
            if registry.by_full_name(blocker[0]) is not None and blocker in issues:
                queue.append(blocker)
    return RunSet(members, tuple(outside), tuple(dict.fromkeys(unwatched)))


@dataclass(frozen=True)
class Decision:
    """One decision event of the run.

    ``name``: ``analyse``, ``final-round``, ``close-blocker``, ``merge`` or
    ``outside-blocker``. ``detail``: the text after the entry (``merge``:
    ``PR #7 ready``; ``outside-blocker``: ``(blocks 43)``), else ``""``.
    ``state``: the dedupe key, the name and the label, plus the PR number
    (``merge``) or the open blockers (``close-blocker``); a readiness change
    alone keeps it, so it is no new event.
    """

    name: str
    key: IssueKey
    detail: str
    state: tuple[object, ...]


@dataclass(frozen=True)
class StatusRow:  # pylint: disable=too-many-instance-attributes
    """One ``status.md`` row; the contract's columns as text (empty string = empty cell).

    ``status``: the status labels joined by ``,``, ``closed`` or ``unknown``
    (not cached). ``blockers``: the open blockers' entries. ``pr``:
    ``#N <readiness>``. ``rank``: ``blocks N``, ``critical``, ``cycle``.
    ``next``: the member's pending decision. ``notes``: ``added``, ``held``,
    ``merge-self``, ``outside``, ``outside (pending)``, ``outside (unwatched
    repo)``, the not-offered reason, ``declined``.
    """

    key: IssueKey
    entry: str
    status: str
    blockers: str
    pr: str
    rank: str
    next: str
    notes: tuple[str, ...]


@dataclass(frozen=True)
class Plan:
    """The decisions and ``status.md`` rows of one pass.

    ``decisions``: member decisions in work order, then ``outside-blocker``
    ones. ``rows``: members in work order, then outside blockers, then the
    children in unwatched repos. ``waiting``: the ``nothing-left`` entries,
    ``(unfinished unheld members, direct outside blockers not added)``;
    ``None`` when nothing-left does not hold.
    """

    decisions: tuple[Decision, ...]
    rows: tuple[StatusRow, ...]
    waiting: tuple[tuple[str, ...], tuple[str, ...]] | None


@dataclass(frozen=True)
class _Choices:
    """The ``run.toml`` key sets, repos lower-cased (the file's spelling may differ)."""

    held: frozenset[IssueKey]
    merge_self: frozenset[IssueKey]
    added: frozenset[IssueKey]
    declined: frozenset[IssueKey]

    @classmethod
    def of(cls, config: RunConfig) -> _Choices:
        """Return the folded key sets of ``config``."""
        return cls(
            _fold(config.held),
            _fold(config.merge_self),
            _fold(config.added),
            _fold(config.declined),
        )


def _fold(keys: Iterable[IssueKey]) -> frozenset[IssueKey]:
    """Return the keys with lower-cased repos."""
    return frozenset((repo.lower(), number) for repo, number in keys)


def _has(keys: frozenset[IssueKey], key: IssueKey) -> bool:
    """Return whether the folded set holds the key, compared case-insensitively."""
    return (key[0].lower(), key[1]) in keys


def _status_text(issue: IssueData | None) -> str:
    """Return the ``status`` column: labels, ``closed`` or ``unknown``."""
    if issue is None:
        return "unknown"
    if issue["state"] == "closed":
        return "closed"
    return ",".join(issue_status(issue)) or "none"


def _readiness(cell: PrCell) -> str:
    """Return ``ready``, ``not ready (<mergeable_state>, <flags>)`` or ``unknown``."""
    if cell.merge_ready:
        return "ready"
    parts = [cell.mergeable_state] if cell.mergeable_state else []
    parts.extend(flag.text for flag in shown_flags(cell.flags))
    return f"not ready ({', '.join(parts)})" if parts else "unknown"


def _pr_text(cell: PrCell | None) -> str:
    """Return the ``PR`` column: ``#N <readiness>``, empty without a PR number."""
    if cell is None or cell.number is None:
        return ""
    return f"#{cell.number} {_readiness(cell)}"


def _finished(issue: IssueData, labels: LabelCatalogue) -> bool:
    """Return whether the issue is closed or at the merged label."""
    return issue["state"] == "closed" or is_merged(issue, labels)


def _single_status(issue: IssueData) -> str | None:
    """Return the issue's status label when it has exactly one."""
    status = issue_status(issue)
    return status[0] if len(status) == 1 else None


def _busy(issue: IssueData, labels: LabelCatalogue) -> bool:
    """Return whether the issue is at a bot step or at ``status-10``."""
    label = _single_status(issue)
    info = labels.status(label) if label is not None else None
    return info is not None and (
        info.category in _BOT_CATEGORIES or info.internal_id == "pr_created"
    )


def _member_decision(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    key: IssueKey,
    issue: IssueData,
    opens: tuple[IssueKey, ...],
    cell: PrCell | None,
    issues: Mapping[IssueKey, IssueData],
    labels: LabelCatalogue,
) -> Decision | None:
    """Return the pending decision of an unheld, unfinished, cached member."""
    label = _single_status(issue)
    info = labels.status(label) if label is not None else None
    if label is None or info is None:
        return None
    kind = info.internal_id
    if kind == "created":
        return Decision("analyse", key, "", ("analyse", label))
    count = issue.get("blocked_by_open")
    if kind == "analysed_awaiting_blocker" and count == 0:
        return Decision("final-round", key, "", ("final-round", label))
    if (
        kind == "analysed_awaiting_blocker"
        and opens
        and len(opens) >= (count or 0)
        and all(b in issues and is_merged(issues[b], labels) for b in opens)
    ):
        return Decision("close-blocker", key, "", ("close-blocker", label, opens))
    if kind == "pr_created" and cell is not None and cell.number is not None:
        detail = f"PR #{cell.number} {_readiness(cell)}"
        return Decision("merge", key, detail, ("merge", label, cell.number))
    return None


def _work_order(
    epic: IssueKey,
    members: Sequence[IssueKey],
    issues: Mapping[IssueKey, IssueData],
    links: LinkIndex,
) -> tuple[list[IssueKey], dict[IssueKey, str]]:
    """Return the members in work order and their ``rank`` texts.

    The epic, when a ``LinkIndex`` parent, is the parent root: its children
    come in epic order, other members follow. Members not cached (or parents
    themselves) are not ranked and go last, in member order.
    """
    cached = [key for key in members if key in issues]
    group = [epic, *cached] if epic in links.is_parent else cached
    graph = work_graph(group, links, issues)
    ranks = rank_work(
        graph.nodes, graph.edges, lambda _: True, unit_weight, graph.extra
    )
    member_set = frozenset(members)
    order: list[IssueKey] = []
    texts: dict[IssueKey, str] = {}
    for rank in ranks:
        if rank.key not in member_set:
            continue
        order.append(rank.key)
        parts = [f"blocks {rank.blocks_count}"] if rank.blocks_count else []
        parts += ["critical"] if rank.on_critical_path else []
        parts += ["cycle"] if rank.in_cycle else []
        texts[rank.key] = ", ".join(parts)
    ranked = frozenset(order)
    order.extend(key for key in members if key not in ranked)
    return order, texts


def _outside_notes(item: Outside, choices: _Choices) -> tuple[str, ...]:
    """Return the notes of an outside blocker's row."""
    if item.reason == UNWATCHED_REPO:
        notes = ["outside (unwatched repo)"]
    elif not item.known:
        notes = ["outside (pending)"]
    else:
        notes = ["outside", *([item.reason] if item.reason else [])]
    if _has(choices.declined, item.key):
        notes.append("declined")
    return tuple(notes)


def _waiting(
    epic: IssueKey,
    order: Sequence[IssueKey],
    run: RunSet,
    issues: Mapping[IssueKey, IssueData],
    labels: LabelCatalogue,
    choices: _Choices,
) -> tuple[tuple[str, ...], tuple[str, ...]] | None:
    """Return the ``nothing-left`` entries; ``None`` while work is going on.

    No member decision may be pending (the caller checks). ``None`` when an
    unheld member is not cached (its state is unknown), when every unheld
    member is finished, or when one is at a bot step or ``status-10``.
    """
    unheld = [key for key in order if not _has(choices.held, key)]
    if any(key not in issues for key in unheld):
        return None
    left = [key for key in unheld if not _finished(issues[key], labels)]
    if not left or any(_busy(issues[key], labels) for key in left):
        return None
    outside = (
        entry_name(item.key, epic)
        for item in run.outside
        if item.direct and not _has(choices.added, item.key)
    )
    return tuple(entry_name(key, epic) for key in left), tuple(outside)


def plan(  # pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-locals
    epic: IssueKey,
    issues: Mapping[IssueKey, IssueData],
    links: LinkIndex,
    prs: Mapping[IssueKey, PrCell],
    run: RunSet,
    config: RunConfig,
    labels: LabelCatalogue,
) -> Plan:
    """Return the run's decisions, ``status.md`` rows and ``nothing-left`` entries.

    Args:
        epic: The epic's key.
        issues: The cached issues.
        links: The link index (``epics``, ``is_parent``, ``open_blockers``).
        prs: The rows' ``PR_CELL`` values, by key.
        run: The run set of this pass.
        config: The ``run.toml`` values; keys compared case-insensitively.
        labels: The workflow labels.

    Returns:
        The decisions and rows from one pass, so ``status.md`` and the
        events agree.
    """
    choices = _Choices.of(config)
    order, ranks = _work_order(epic, run.members, issues, links)
    decisions: list[Decision] = []
    rows: list[StatusRow] = []
    for key in order:
        issue = issues.get(key)
        opens = tuple(links.open_blockers.get(key, ()))
        cell = prs.get(key)
        held = _has(choices.held, key)
        decision = None
        if issue is not None and not held and not _finished(issue, labels):
            decision = _member_decision(key, issue, opens, cell, issues, labels)
        if decision is not None:
            decisions.append(decision)
        notes = (
            name
            for name, keys in (
                ("added", choices.added),
                ("held", choices.held),
                ("merge-self", choices.merge_self),
            )
            if _has(keys, key)
        )
        rows.append(
            StatusRow(
                key,
                entry_name(key, epic),
                _status_text(issue),
                ", ".join(entry_name(b, epic) for b in opens),
                _pr_text(cell),
                ranks.get(key, ""),
                decision.name if decision is not None else "",
                tuple(notes),
            )
        )
    waiting = None if decisions else _waiting(epic, order, run, issues, labels, choices)
    for item in run.outside:
        opens = tuple(links.open_blockers.get(item.key, ()))
        rows.append(
            StatusRow(
                item.key,
                entry_name(item.key, epic),
                _status_text(issues.get(item.key)),
                ", ".join(entry_name(b, epic) for b in opens),
                _pr_text(prs.get(item.key)),
                "",
                "",
                _outside_notes(item, choices),
            )
        )
        if (
            item.direct
            and item.known
            and not item.reason
            and not _has(choices.added, item.key)
            and not _has(choices.declined, item.key)
        ):
            detail = f"(blocks {entry_name(item.blocks, epic)})"
            decisions.append(
                Decision(OUTSIDE_BLOCKER, item.key, detail, (OUTSIDE_BLOCKER,))
            )
    shown = {row.key for row in rows}
    rows.extend(
        StatusRow(
            key,
            entry_name(key, epic),
            "unknown",
            "",
            "",
            "",
            "",
            ("outside (unwatched repo)",),
        )
        for key in run.unwatched_children
        if key not in shown
    )
    return Plan(tuple(decisions), tuple(rows), waiting)


def _cell(text: str) -> str:
    """Return the text with ``|`` escaped for a Markdown table cell."""
    return text.replace("|", "\\|")


def status_markdown(
    epic_entry: str, merge: bool | None, rows: Sequence[StatusRow]
) -> str:
    """Render ``status.md``: title, ``merge: on | off | config`` line, one row per StatusRow.

    Args:
        epic_entry: The epic as named in the title.
        merge: ``run.toml``'s ``merge``; ``None`` (absent) renders ``config``.
        rows: The rows, numbered in this order.

    Returns:
        The whole file text. No time stamp: the same input gives the same
        text, so an unchanged file is not rewritten.
    """
    merge_text = "config" if merge is None else ("on" if merge else "off")
    lines = [
        f"# Epic run {epic_entry}",
        "",
        f"merge: {merge_text}",
        "",
        "| " + " | ".join(_COLUMNS) + " |",
        "|" + "---|" * len(_COLUMNS),
    ]
    for position, row in enumerate(rows, 1):
        cells = (
            str(position),
            row.entry,
            row.status,
            row.blockers,
            row.pr,
            row.rank,
            row.next,
            ", ".join(row.notes),
        )
        lines.append("| " + " | ".join(_cell(text) for text in cells) + " |")
    return "\n".join(lines) + "\n"
