"""Publish pipeline: from the engine state to one ``HubSnapshot``.

Pure apart from reading the bundled ``labels.json`` once per publish. Stages:
Show filter → label catalogue → link index → pre-assess pass (``STATUS_ROWS``)
→ ``AssessContext`` → row selectors → ``assess_row`` → first-seen statuses →
highlight + render values → PR rows (``OPEN_PRS``, never dimmed) → Show +
column filters → grouper (issue rows) → PR group appended → favourites lift
(skipped with the Pinned & starred group off) → label groups lift → header
attention → footer.

A footer-only publish (``footer_snapshot``) skips the row stages: it keeps the
previous rows and groups while ``rows_reusable`` holds for the last full build.
"""

from __future__ import annotations

import dataclasses
import functools
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.vscodeclaude.status import status_rows
from mcp_coder.workflows.vscodeclaude.types import (
    SessionAssessment,
    StatusRow,
    VSCodeClaudeSession,
)

from .actions.base import Action
from .assess.base import RowContributor, assess_row
from .cycles.base import launch_repo_sets
from .filters import (
    COLUMN_FILTERS_KEY,
    Filters,
    ValueFn,
    apply_filters,
    clean_column_filters,
    filterable_columns,
)
from .footer.base import FooterSegment
from .groups import (
    Grouper,
    append_pr_group,
    lift_favourites,
    lift_label_groups,
    with_header_attention,
)
from .labels import load_label_catalogue
from .links import LinkIndexBuilder, build_links
from .model import (
    ISSUE,
    AssessContext,
    Fact,
    HubSnapshot,
    IssueKey,
    PartKey,
    RepoName,
    RepoRef,
    RepoState,
    RowFacts,
    RowView,
    ViewMode,
    empty_snapshot,
)
from .options import HubOptions
from .pr_rows import build_pr_rows
from .render import make_finisher
from .repos import RepoRegistry
from .rows.base import RowSelector, run_selectors
from .rows.extra_labels import EXTRA_LABELS_KEY, clean_extra_labels
from .settings import Settings, SettingsLoadProblem
from .sources.cpu import SOURCE_NAME as CPU_SOURCE
from .sources.issue_cache import LAUNCH_PREVIEW, ME, SOURCE_NAME, LaunchPreview
from .sources.open_prs import OPEN_PRS
from .sources.pr_health import PR
from .sources.sessions import SESSIONS, SessionPart
from .staleness import (
    STALE_FACTOR,
    STATUS_ROWS_NAME,
    global_stale,
    next_stale_at,
    row_stale,
)
from .state import StateView
from .view_modes import apply_highlight, resolve_view_mode

if TYPE_CHECKING:
    from .columns.base import ColumnSpec

STATUS_ROWS: PartKey[tuple[StatusRow, ...]] = PartKey(STATUS_ROWS_NAME)
"""Engine-derived global part: the raw ``status_rows`` result of the publish."""


@dataclass(frozen=True)
class Registries:  # pylint: disable=too-many-instance-attributes
    """The registered stages a publish runs.

    ``actions`` are the candidates of each row's inline action. Nothing under
    ``actions/`` or ``assess/`` may import this module (runtime import here).
    """

    selectors: Sequence[RowSelector]
    contributors: Sequence[RowContributor]
    view_modes: Sequence[ViewMode]
    link_builders: Sequence[LinkIndexBuilder]
    grouper: Grouper
    segments: Sequence[FooterSegment]
    columns: Sequence[ColumnSpec] = ()
    actions: Sequence[Action] = ()


@dataclass(frozen=True)
class PublishInputs:  # pylint: disable=too-many-instance-attributes
    """Everything one publish reads besides the registries.

    ``intervals`` are the current (policy) intervals per producer name;
    ``paused_until`` is set during a rate-limit pause (nothing is stale then).
    """

    state: StateView
    registry: RepoRegistry
    config_error: str | None
    settings: Settings
    options: HubOptions
    now: datetime
    intervals: Mapping[str, timedelta | None] = field(default_factory=dict)
    paused_until: datetime | None = None
    settings_problem: SettingsLoadProblem | None = None


def _global_value(state: StateView, producer: str, key: PartKey[Any]) -> Any:
    fact = state.global_facts.get(producer, {}).get(key)
    return fact.value if fact is not None else None


def pre_assess(state: StateView) -> tuple[StatusRow, ...]:
    """Run G2's ``status_rows`` on the stored sessions and launch preview.

    Returns:
        The raw rows; duplicate sessions keep one row each.
    """
    parts: list[SessionPart] = [
        part
        for fact in state.row_facts.get(SESSIONS.name, {}).values()
        for part in (fact.value or ())
    ]
    sessions: list[VSCodeClaudeSession] = [part.session for part in parts]
    assessments: dict[str, SessionAssessment] = {
        part.session["folder"]: part.assessment for part in parts
    }
    to_be_deleted = {
        Path(part.session["folder"]).name for part in parts if part.to_be_deleted
    }
    preview = _global_value(state, SOURCE_NAME, LAUNCH_PREVIEW)
    if not isinstance(preview, LaunchPreview):
        preview = LaunchPreview()
    return tuple(
        status_rows(
            sessions,
            assessments,
            list(preview.eligible),
            set(preview.needs_branch),
            set(preview.untrusted),
            to_be_deleted,
            repo_filter=None,
        )
    )


def _shown_refs(registry: RepoRegistry, settings: Settings) -> dict[str, RepoRef]:
    """Return the shown repos keyed by casefolded full name."""
    return {
        ref.full_name.casefold(): ref
        for ref in registry.refs
        if settings.get(f"repos.{ref.name}.show")
    }


def _repo_stale(inputs: PublishInputs, fetched: datetime | None) -> bool:
    """Return whether a repo's issue set is older than ``issue_cache`` allows."""
    interval = inputs.intervals.get(SOURCE_NAME)
    if inputs.paused_until is not None or interval is None or fetched is None:
        return False
    return inputs.now - fetched > STALE_FACTOR * interval


def _repo_states(inputs: PublishInputs) -> dict[RepoName, RepoState]:
    """Return the state of every shown repo.

    A repo with Show off is not polled (D-28), so its old fetch time and
    errors would mark it stale for good; it is left out.

    Returns:
        ``RepoState`` per shown repo, registry errors included.
    """
    state, settings = inputs.state, inputs.settings
    paused = inputs.paused_until is not None
    repos: dict[RepoName, RepoState] = {}
    for ref in inputs.registry.refs:
        if not settings.get(f"repos.{ref.name}.show"):
            continue
        fetched = state.repo_fetched.get(ref.name)
        repos[ref.name] = RepoState(
            last_fetched=fetched,
            stale=_repo_stale(inputs, fetched),
            paused=paused,
            error=state.repo_errors.get(ref.name),
        )
    for name, error in inputs.registry.errors.items():
        if settings.get(f"repos.{name}.show"):
            repos[name] = RepoState(paused=paused, error=error)
    return repos


def _filter_value(row: RowView, column_id: str) -> Sequence[str]:
    """Return the precomputed filter values of ``column_id`` (``()`` for none)."""
    return row.render[column_id].filter_values or ()


def _filter_lookups(ids: Iterable[str]) -> dict[str, ValueFn]:
    """Return per filterable column id a lookup of the rendered filter values."""
    return {cid: functools.partial(_filter_value, column_id=cid) for cid in ids}


def reuse_previous(prev: HubSnapshot, new: HubSnapshot) -> HubSnapshot:
    """Swap rows equal to ``prev``'s for ``prev``'s objects; reuse ``prev.groups`` when all nodes are equal.

    Front-ends decide "unchanged" by identity, so a row or group tree that did
    not change between two publishes must be the same object. Equality is
    ``RowView.__eq__``: the render fields follow from the compared fields and
    the fixed column set, so they are left out.

    Returns:
        A snapshot equal to ``new``; only object identities differ.
    """
    old = {row.key: row for row in prev.scope_rows}
    scope_rows = tuple(
        old[row.key] if row.key in old and old[row.key] == row else row
        for row in new.scope_rows
    )
    by_key = {row.key: row for row in scope_rows}

    def pick(row: RowView) -> RowView:
        return by_key.get(row.key, row)

    rows = tuple(pick(row) for row in new.rows)
    groups = tuple(
        dataclasses.replace(
            node,
            row=pick(node.row) if node.row is not None else None,
            children=[pick(child) for child in node.children],
        )
        for node in new.groups
    )
    if len(groups) == len(prev.groups) and all(
        a == b for a, b in zip(groups, prev.groups, strict=True)
    ):
        groups = prev.groups
    return dataclasses.replace(new, scope_rows=scope_rows, rows=rows, groups=groups)


def build_snapshot(  # pylint: disable=too-many-locals
    inputs: PublishInputs, registries: Registries
) -> tuple[HubSnapshot, dict[IssueKey, tuple[str | None, datetime]]]:
    """Run the publish pipeline once.

    Returns:
        The snapshot and the first-seen statuses to record: every scope row
        whose resolved status differs from the one stored in its memory.
    """
    state, registry, settings, now = (
        inputs.state,
        inputs.registry,
        inputs.settings,
        inputs.now,
    )
    shown = _shown_refs(registry, settings)
    issue_facts: dict[IssueKey, Fact[IssueData]] = {
        key: fact
        for key, fact in state.issues.items()
        if key[0].casefold() in shown and fact.value is not None
    }
    issues: dict[IssueKey, IssueData] = {
        key: fact.value for key, fact in issue_facts.items() if fact.value is not None
    }
    catalogue = load_label_catalogue()
    links = build_links(registries.link_builders, issues, catalogue, registry)

    raw = pre_assess(state)
    global_facts = _merged_globals(state)
    global_facts[STATUS_ROWS] = Fact(raw, now)
    me_fact = global_facts.get(ME)
    by_key: dict[IssueKey, StatusRow] = {}
    for status_row in raw:
        key = registry.canonical_key(status_row.repo_full_name, status_row.number)
        if key is not None:
            by_key.setdefault(key, status_row)
    ctx = AssessContext(
        labels=catalogue,
        repos=registry,
        options=inputs.options,
        settings=settings,
        me=me_fact.value if me_fact is not None else None,
        links=links,
        status_rows=by_key,
        memory=state.memory,
        global_facts=global_facts,
        now=now,
    )

    parts = {
        key: {
            producer: facts[key]
            for producer, facts in state.row_facts.items()
            if key in facts
        }
        for key in issue_facts
    }
    row_facts = {
        key: RowFacts(
            key=key, repo=shown[key[0].casefold()], issue=fact, _parts=parts[key]
        )
        for key, fact in issue_facts.items()
    }
    paused = inputs.paused_until is not None
    stale_globals = current_stale_globals(inputs)

    def stale(key: IssueKey) -> frozenset[str]:
        if paused:
            return frozenset()
        return row_stale(
            issue_facts[key], parts[key], stale_globals, inputs.intervals, now
        )

    mode = resolve_view_mode(registries.view_modes, settings.get("view_mode"))
    selected = run_selectors(registries.selectors, mode.scope, issues, row_facts, ctx)
    assessed = sorted(
        (
            assess_row(
                row_facts[key],
                ctx,
                registries.contributors,
                selected_by=names,
                stale=stale(key),
            )
            for key, names in selected.items()
        ),
        key=lambda row: row.priority,
    )

    first_seen: dict[IssueKey, tuple[str | None, datetime]] = {}
    for row in assessed:
        status_name = row.status.name if row.status is not None else None
        memory = state.memory.get(row.key)
        stored = memory.status_first_seen_at if memory is not None else None
        if stored is None or stored[0] != status_name:
            first_seen[row.key] = (status_name, now)

    # Inline actions' ``applies`` see the build's data, not yet its rows.
    provisional = dataclasses.replace(
        empty_snapshot(mode, now),
        issues=issues,
        global_facts=global_facts,
        links=links,
    )
    finish = make_finisher(registries.columns, registries.actions, provisional)
    pr_stale = (
        frozenset({PR.name, ISSUE})
        if OPEN_PRS.name in stale_globals and not paused
        else frozenset()
    )
    open_prs = global_facts.get(OPEN_PRS)
    pr_rows = build_pr_rows(
        open_prs.value if open_prs is not None else None, ctx, shown, pr_stale
    )
    # PR rows are never dimmed, also in "Next tasks in groups".
    scope_rows = apply_highlight(assessed, mode, links, finish=finish) + tuple(
        finish(row, False) for row in pr_rows
    )
    filterable = filterable_columns(registries.columns)
    saved_filters = clean_column_filters(settings.get(COLUMN_FILTERS_KEY, {}))
    column_filters = {cid: ex for cid, ex in saved_filters.items() if cid in filterable}
    filters = Filters.from_settings(settings)
    rows = apply_filters(
        scope_rows,
        filters,
        column_filters=column_filters,
        columns=_filter_lookups(filterable),
    )
    issue_rows = [row for row in rows if row.kind == "issue"]
    grouped = append_pr_group(registries.grouper.group(issue_rows, links, issues), rows)
    groups = lift_favourites(grouped, rows) if filters.show_favourites else grouped
    groups = lift_label_groups(
        groups,
        rows,
        clean_extra_labels(settings.get(EXTRA_LABELS_KEY, [])),
        favourites_lifted=filters.show_favourites,
    )
    groups = with_header_attention(groups)
    snapshot = HubSnapshot(
        issues=issues,
        global_facts=global_facts,
        links=links,
        view_mode=mode,
        scope_rows=scope_rows,
        rows=rows,
        groups=tuple(groups),
        footer=(),
        column_filters=column_filters,
        **_envelope(inputs),
    )
    return _with_footer(snapshot, registries.segments), first_seen


def _merged_globals(state: StateView) -> dict[PartKey[Any], Fact[Any]]:
    """Return the global facts of every producer in one mapping."""
    merged: dict[PartKey[Any], Fact[Any]] = {}
    for facts in state.global_facts.values():
        merged.update(facts)
    return merged


def _envelope(inputs: PublishInputs) -> dict[str, Any]:
    """Return the snapshot fields that do not depend on the rows."""
    return {
        "repos": _repo_states(inputs),
        "sources": inputs.state.sources,
        "cycles": {
            name: dataclasses.replace(cycle, paused_until=inputs.paused_until)
            for name, cycle in inputs.state.cycles.items()
        },
        "taken_at": inputs.now,
        "paused_until": inputs.paused_until,
        "config_error": inputs.config_error,
        "settings_problem": inputs.settings_problem,
        "launch_repos": launch_repo_sets(
            inputs.registry, inputs.settings, inputs.options, inputs.config_error
        ),
    }


def _with_footer(
    snapshot: HubSnapshot, segments: Sequence[FooterSegment]
) -> HubSnapshot:
    """Return ``snapshot`` with the footer its segments render from it."""
    footer = tuple(
        dataclasses.replace(item, id=segment.id, zone=segment.zone)
        for segment in sorted(segments, key=lambda s: s.order)
        if (item := segment.render(snapshot)) is not None
    )
    return dataclasses.replace(snapshot, footer=footer)


# --------------------------------------------------------------- footer-only


FOOTER_ONLY_SOURCES: frozenset[str] = frozenset({CPU_SOURCE})
"""Sources whose successful polls only change the footer (no row reads their facts)."""

FULL_BUILD_FLOOR = timedelta(seconds=30)
"""Contributors read ``now`` (Jenkins running minutes, mismatch rules): rebuild at least this often."""


@dataclass(frozen=True)
class FullBuild:
    """Marks of the last full build that decide whether its rows still hold.

    ``deadline`` is when the first fact the build read turns stale by age
    (``None``: never, or paused); ``stale_globals`` the build's stale global
    part names.
    """

    at: datetime
    deadline: datetime | None
    stale_globals: frozenset[str]
    paused: bool


def current_stale_globals(inputs: PublishInputs) -> frozenset[str]:
    """Return the stale global part names; none during a rate-limit pause."""
    if inputs.paused_until is not None:
        return frozenset()
    return global_stale(inputs.state.global_facts, inputs.intervals, inputs.now)


def full_build(inputs: PublishInputs) -> FullBuild:
    """Return the marks of a full build from ``inputs``.

    The deadline covers the shown issues, their row facts and the global facts
    except those of ``FOOTER_ONLY_SOURCES``: footer-only publishes refresh
    those, so a deadline frozen here would expire after a few of their
    intervals. Their staleness is caught by ``current_stale_globals`` at every
    publish instead.

    Returns:
        ``FullBuild`` at ``inputs.now``; no deadline while paused.
    """
    state = inputs.state
    paused = inputs.paused_until is not None
    deadline: datetime | None = None
    if not paused:
        shown = _shown_refs(inputs.registry, inputs.settings)
        keys = [
            key
            for key, fact in state.issues.items()
            if key[0].casefold() in shown and fact.value is not None
        ]
        facts: list[tuple[str, Fact[Any]]] = [
            (SOURCE_NAME, state.issues[key]) for key in keys
        ]
        for producer, row_facts in state.row_facts.items():
            facts.extend((producer, row_facts[key]) for key in keys if key in row_facts)
        for producer, global_facts in state.global_facts.items():
            if producer not in FOOTER_ONLY_SOURCES:
                facts.extend((producer, fact) for fact in global_facts.values())
        deadline = next_stale_at(facts, inputs.intervals, inputs.now)
    return FullBuild(
        at=inputs.now,
        deadline=deadline,
        stale_globals=current_stale_globals(inputs),
        paused=paused,
    )


def rows_reusable(last: FullBuild, inputs: PublishInputs) -> bool:
    """Return whether the rows of the last full build still hold at ``inputs``.

    They do while the build is younger than ``FULL_BUILD_FLOOR``, before its
    stale deadline, with the same pause state and the same stale global parts.
    """
    return (
        inputs.now - last.at < FULL_BUILD_FLOOR
        and (last.deadline is None or inputs.now < last.deadline)
        and (inputs.paused_until is not None) == last.paused
        and current_stale_globals(inputs) == last.stale_globals
    )


def footer_snapshot(
    prev: HubSnapshot, inputs: PublishInputs, registries: Registries
) -> HubSnapshot:
    """Return ``prev`` with a fresh envelope, global facts and footer.

    Issues, links, view mode, rows, groups and column filters are ``prev``'s
    objects; ``STATUS_ROWS`` stays ``prev``'s (no pre-assess pass runs).

    Returns:
        The footer-only snapshot.
    """
    global_facts = _merged_globals(inputs.state)
    if STATUS_ROWS in prev.global_facts:
        global_facts[STATUS_ROWS] = prev.global_facts[STATUS_ROWS]
    snapshot = dataclasses.replace(prev, global_facts=global_facts, **_envelope(inputs))
    return _with_footer(snapshot, registries.segments)
