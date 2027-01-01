"""Core value types of the hub: keys, facts, rows, groups and the snapshot.

Field definitions follow ``docs/hub/data-model.md`` §1, §3, §4.10 and §4.11.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import IntEnum
from typing import Any, Generic, Literal, TypeVar, cast

from mcp_coder.config.label_config import Category, LabelCatalogue, StatusInfo
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.vscodeclaude.types import StatusRow

from .memory import RowMemory
from .options import HubOptions
from .repos import ConfigProblem, RepoName, RepoRef, RepoRegistry
from .settings import Settings, SettingsLoadProblem

__all__ = [
    "CONFIG_ERROR_ACTION",
    "ISSUE",
    "AssessContext",
    "Attention",
    "CellKey",
    "CellMap",
    "CellRender",
    "ConfigProblem",
    "Cost",
    "CycleState",
    "Fact",
    "FooterItem",
    "FooterZone",
    "GroupKey",
    "GroupNode",
    "Highlight",
    "HoldReason",
    "HubSnapshot",
    "IssueKey",
    "LinkIndex",
    "PartKey",
    "RepoName",
    "RepoRef",
    "RepoState",
    "RowFacts",
    "RowView",
    "Scope",
    "SourceState",
    "StatusInfo",
    "ViewMode",
    "WorkOrder",
    "empty_snapshot",
]

T = TypeVar("T")

IssueKey = tuple[str, int]
GroupKey = IssueKey

ISSUE = "issue"
"""Reserved part name of the issue fact itself (``ColumnSpec.parts``, staleness)."""
CONFIG_ERROR_ACTION = "config_error_dialog"
"""Action id a click on the footer's config error runs."""

Cost = Literal["github", "local"]
Scope = Literal["active", "groups", "all"]
Highlight = Literal["colours", "active", "next"]
Assignment = Literal["me", "other", "none"]
FooterZone = Literal["left", "centre", "right"]


@dataclass(frozen=True)
class Fact(Generic[T]):
    """One source's knowledge of one issue, or of one global part."""

    value: T | None
    fetched_at: datetime | None
    error: str | None = None


@dataclass(frozen=True)
class PartKey(Generic[T]):
    """Typed key of a fact part; declared in the producing source's module."""

    name: str


@dataclass(frozen=True)
class CellKey(Generic[T]):
    """Typed key of a per-row view value; declared in the contributor's module."""

    name: str


@dataclass(frozen=True)
class RowFacts:
    """Everything the sources know about one issue."""

    key: IssueKey
    repo: RepoRef
    issue: Fact[IssueData]
    _parts: Mapping[str, Fact[Any]] = field(default_factory=dict, repr=False)

    def get(self, key: PartKey[T]) -> Fact[T] | None:
        """Return the part's fact; ``None`` when the part does not apply."""
        return cast("Fact[T] | None", self._parts.get(key.name))


class Attention(IntEnum):
    """Row attention level; a row's level is the max over contributors."""

    NONE = 0
    YELLOW = 1
    RED = 2
    DARK_RED = 3


@dataclass(frozen=True)
class HoldReason:
    """One reason a row is held (generic; later steps add specific kinds)."""

    text: str


@dataclass(frozen=True)
class CellMap:
    """Per-row view values keyed by ``CellKey`` name."""

    values: Mapping[str, object] = field(default_factory=dict)

    def get(self, key: CellKey[T]) -> T | None:
        """Return the cell value; ``None`` when unset."""
        return cast("T | None", self.values.get(key.name))


@dataclass(frozen=True)
class WorkOrder:
    """Work-order metrics of one ranked issue in its work group."""

    position: int
    """1-based position in the work group's ranking."""
    blocks_count: int
    """Open nodes transitively waiting behind this one."""
    on_critical_path: bool
    in_cycle: bool


@dataclass(frozen=True)
class LinkIndex:
    """Cross-row facts (data-model §3 layer 2a); empty until a builder fills it.

    ``components`` maps every open cached issue to its work group's key;
    ``headers`` maps each group key to its header issue, ``None`` when the
    group has several chain heads or a cycle. ``progress`` is an epic's
    ``(done, total)`` children; ``open_blockers`` lists an issue's blockers
    whose resolved state is open. ``work_order`` holds the ranking of each
    non-parent issue in a work group with at least two such issues.
    ``closed_groups`` maps every closed cached issue to the group its row
    joins (parent, else a direct blocked-by link to an open issue, else its
    own key); closed issues are never in ``components``.
    """

    blocking: Mapping[IssueKey, tuple[IssueKey, ...]] = field(default_factory=dict)
    epics: Mapping[IssueKey, tuple[IssueKey, ...]] = field(default_factory=dict)
    is_parent: frozenset[IssueKey] = frozenset()
    components: Mapping[IssueKey, GroupKey] = field(default_factory=dict)
    next_in_epic: frozenset[IssueKey] = frozenset()
    next_to_pick: frozenset[IssueKey] = frozenset()
    progress: Mapping[IssueKey, tuple[int, int]] = field(default_factory=dict)
    headers: Mapping[GroupKey, IssueKey | None] = field(default_factory=dict)
    open_blockers: Mapping[IssueKey, tuple[IssueKey, ...]] = field(default_factory=dict)
    work_order: Mapping[IssueKey, WorkOrder] = field(default_factory=dict)
    closed_groups: Mapping[IssueKey, GroupKey] = field(default_factory=dict)


@dataclass(frozen=True)
class ViewMode:
    """Which rows are listed (``scope``) and which are not dimmed (``highlight``)."""

    id: str
    label: str
    order: int
    scope: Scope
    highlight: Highlight


@dataclass(frozen=True, slots=True)
class CellRender:
    """Render-ready values of one cell, computed once per snapshot (render stage)."""

    text: str
    colour: str | None
    """The column's own background, ``#rrggbb``; ``None``: attention tint / none."""
    grey: bool
    """Dimmed row, or the column reads a stale part."""
    sort_key: Any
    filter_values: tuple[str, ...] | None
    """``None``: the column has no filter."""
    link: str | None
    chip: str | None
    """``#rrggbb`` of the colour square before the text."""


@dataclass(frozen=True)
class RowView:
    """What front-ends render for one row (data-model §4.10).

    ``render`` is set by the render stage and follows from the other fields
    and the fixed column set, so it takes no part in equality.
    """

    key: IssueKey
    repo_name: RepoName
    title: str
    url: str
    selected_by: tuple[str, ...]
    context: bool
    status: StatusInfo | None
    category: Category | None
    assignment: Assignment
    attention: Attention
    attention_reasons: tuple[str, ...]
    held: bool
    hold_reasons: tuple[HoldReason, ...]
    next_action: str
    why: tuple[str, ...]
    cells: CellMap
    priority: tuple[Any, ...]
    stale: frozenset[str]
    next_to_pick: bool
    dimmed: bool
    busy: str | None
    kind: Literal["issue", "pr"] = "issue"
    """``"pr"``: an open PR without an issue row; ``key`` is the PR's number."""
    render: Mapping[str, CellRender] = field(default_factory=dict, compare=False)
    """Render-ready values per column id (render stage)."""


@dataclass(frozen=True)
class GroupNode:
    """One node of the row tree; ``key`` is stable across snapshots.

    A leaf is a node with a row and no children.
    """

    key: GroupKey
    label: str
    row: RowView | None
    children: list[GroupNode]
    summary: str | None
    attention: Attention = Attention.NONE
    """Worst attention of the non-context descendant rows; ``NONE`` without children."""
    attention_lines: tuple[str, ...] = ()
    """One line per descendant row needing attention (red / dark red, non-context), tree order.

    The header's "need attention" count is ``len(attention_lines)``.
    """


@dataclass(frozen=True)
class FooterItem:
    """One footer segment's text.

    ``id`` and ``zone`` are copied from the rendering segment by
    ``publish.build_snapshot``; renderers leave them at their defaults.
    ``action`` is the segment's too, unless the renderer sets one: that one
    wins.
    """

    text: str
    tooltip: str | None = None
    attention: Attention = Attention.NONE
    id: str = ""
    zone: FooterZone = "left"
    action: str | None = None
    """Registered action id a click on the item runs; ``None`` is display-only."""


@dataclass(frozen=True)
class RepoState:
    """Per-repo engine state."""

    last_fetched: datetime | None = None
    stale: bool = False
    paused: bool = False
    error: str | None = None


@dataclass(frozen=True)
class SourceState:
    """Per-source engine state; ``last_error`` is ``None`` after a successful run."""

    last_ok: datetime | None = None
    last_error: str | None = None
    next_due: datetime | None = None
    running: bool = False
    last_started: datetime | None = None


@dataclass(frozen=True)
class CycleState:
    """Per-cycle engine state."""

    running: bool = False
    last_run: datetime | None = None
    last_error: str | None = None
    paused_until: datetime | None = None
    rate_limited: bool = False
    """Whether the last run returned a rate limit with its result."""


@dataclass(frozen=True)
class AssessContext:
    """Reference data for one publish, built before the row selectors."""

    labels: LabelCatalogue
    repos: RepoRegistry
    options: HubOptions
    settings: Settings
    me: str | None
    links: LinkIndex
    status_rows: Mapping[IssueKey, StatusRow]
    memory: Mapping[IssueKey, RowMemory]
    global_facts: Mapping[PartKey[Any], Fact[Any]]
    now: datetime


@dataclass(frozen=True)
class HubSnapshot:
    """One published state of the hub (data-model §4.11)."""

    issues: Mapping[IssueKey, IssueData]
    global_facts: Mapping[PartKey[Any], Fact[Any]]
    links: LinkIndex
    view_mode: ViewMode
    scope_rows: tuple[RowView, ...]
    rows: tuple[RowView, ...]
    groups: tuple[GroupNode, ...]
    footer: tuple[FooterItem, ...]
    repos: Mapping[RepoName, RepoState]
    sources: Mapping[str, SourceState]
    cycles: Mapping[str, CycleState]
    taken_at: datetime
    paused_until: datetime | None = None
    config_error: ConfigProblem | None = None
    column_filters: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    """Excluded values per registered filterable column (dormant filters left out)."""
    settings_problem: SettingsLoadProblem | None = None
    """Why the settings did not come from a readable hub.json; ``settings_notice`` footer."""
    launch_repos: Mapping[str, tuple[RepoName, ...]] = field(default_factory=dict)
    """Repo set per launch toggle (``"bot"``, ``"interactive"``).

    A key only while the global toggle is on, without ``--no-launch`` and
    without a ``config_error``; ``()`` = no repo enabled.
    """
    hidden_by_show: int = 0
    """Scope rows hidden by a Show button (``filters.count_hidden_by_show``); column filters not counted."""


def empty_snapshot(view_mode: ViewMode, now: datetime) -> HubSnapshot:
    """Return a snapshot without issues, rows or state."""
    return HubSnapshot(
        issues={},
        global_facts={},
        links=LinkIndex(),
        view_mode=view_mode,
        scope_rows=(),
        rows=(),
        groups=(),
        footer=(),
        repos={},
        sources={},
        cycles={},
        taken_at=now,
    )
