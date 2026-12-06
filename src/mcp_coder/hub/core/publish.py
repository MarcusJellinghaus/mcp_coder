"""Publish pipeline: from the engine state to one ``HubSnapshot``.

Pure apart from reading the bundled ``labels.json`` once per publish. Stages:
Show filter → label catalogue → link index → pre-assess pass (``STATUS_ROWS``)
→ ``AssessContext`` → row selectors → ``assess_row`` → first-seen statuses →
highlight → filters → grouper → footer.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.vscodeclaude.status import status_rows
from mcp_coder.workflows.vscodeclaude.types import (
    SessionAssessment,
    StatusRow,
    VSCodeClaudeSession,
)

from .assess.base import RowContributor, assess_row
from .filters import Filters, apply_filters
from .footer.base import FooterSegment
from .groups import Grouper
from .labels import load_label_catalogue
from .links import LinkIndexBuilder, build_links
from .model import (
    AssessContext,
    Fact,
    HubSnapshot,
    IssueKey,
    PartKey,
    RepoName,
    RepoRef,
    RepoState,
    RowFacts,
    ViewMode,
)
from .options import HubOptions
from .repos import RepoRegistry
from .rows.base import RowSelector, run_selectors
from .settings import Settings
from .sources.issue_cache import LAUNCH_PREVIEW, ME, SOURCE_NAME, LaunchPreview
from .sources.sessions import SESSIONS, SessionPart
from .state import StateView
from .view_modes import apply_highlight, resolve_view_mode

STATUS_ROWS: PartKey[tuple[StatusRow, ...]] = PartKey("status_rows")
"""Engine-derived global part: the raw ``status_rows`` result of the publish."""


@dataclass(frozen=True)
class Registries:
    """The registered stages a publish runs."""

    selectors: Sequence[RowSelector]
    contributors: Sequence[RowContributor]
    view_modes: Sequence[ViewMode]
    link_builders: Sequence[LinkIndexBuilder]
    grouper: Grouper
    segments: Sequence[FooterSegment]


@dataclass(frozen=True)
class PublishInputs:
    """Everything one publish reads besides the registries."""

    state: StateView
    registry: RepoRegistry
    config_error: str | None
    settings: Settings
    options: HubOptions
    now: datetime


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


def _repo_states(inputs: PublishInputs) -> dict[RepoName, RepoState]:
    state = inputs.state
    repos = {
        ref.name: RepoState(
            last_fetched=state.repo_fetched.get(ref.name),
            error=state.repo_errors.get(ref.name),
        )
        for ref in inputs.registry.refs
    }
    for name, error in inputs.registry.errors.items():
        repos[name] = RepoState(error=error)
    return repos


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
    global_facts: dict[PartKey[Any], Fact[Any]] = {}
    for facts in state.global_facts.values():
        global_facts.update(facts)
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

    row_facts = {
        key: RowFacts(
            key=key,
            repo=shown[key[0].casefold()],
            issue=fact,
            _parts={
                producer: facts[key]
                for producer, facts in state.row_facts.items()
                if key in facts
            },
        )
        for key, fact in issue_facts.items()
    }
    mode = resolve_view_mode(registries.view_modes, settings.get("view_mode"))
    selected = run_selectors(registries.selectors, mode.scope, issues, row_facts, ctx)
    assessed = sorted(
        (
            assess_row(
                row_facts[key],
                ctx,
                registries.contributors,
                selected_by=names,
                stale=frozenset(),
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

    scope_rows = apply_highlight(assessed, mode, links)
    rows = apply_filters(scope_rows, Filters.from_settings(settings))
    snapshot = HubSnapshot(
        issues=issues,
        global_facts=global_facts,
        links=links,
        view_mode=mode,
        scope_rows=scope_rows,
        rows=rows,
        groups=tuple(registries.grouper.group(rows, links, issues)),
        footer=(),
        repos=_repo_states(inputs),
        sources=state.sources,
        cycles=state.cycles,
        taken_at=now,
        config_error=inputs.config_error,
    )
    footer = tuple(
        item
        for segment in sorted(registries.segments, key=lambda s: s.order)
        if (item := segment.render(snapshot)) is not None
    )
    return dataclasses.replace(snapshot, footer=footer), first_seen
