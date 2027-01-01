"""Tests for hub.core.publish: the pre-assess pass and ``build_snapshot``."""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any, cast

import pytest

from mcp_coder.config.label_config import LabelCatalogue, load_label_catalogue
from mcp_coder.hub.core import publish
from mcp_coder.hub.core.assess import CONTRIBUTORS
from mcp_coder.hub.core.assess.base import RowContributor, RowDraft
from mcp_coder.hub.core.columns.basic import REPO_COLUMN
from mcp_coder.hub.core.footer.base import FooterSegment
from mcp_coder.hub.core.groups import GROUPER, FlatGrouper
from mcp_coder.hub.core.links import LINK_INDEX_BUILDERS, LinkIndexBuilder
from mcp_coder.hub.core.memory import RowMemory
from mcp_coder.hub.core.model import (
    AssessContext,
    CellKey,
    Fact,
    FooterItem,
    GroupNode,
    IssueKey,
    LinkIndex,
    RowFacts,
)
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.publish import (
    STATUS_ROWS,
    PublishInputs,
    Registries,
    build_snapshot,
    pre_assess,
)
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.rows import ROW_SELECTORS
from mcp_coder.hub.core.rows.base import RowSelector
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.issue_cache import LAUNCH_PREVIEW, LaunchPreview
from mcp_coder.hub.core.sources.sessions import SESSIONS, SessionPart
from mcp_coder.hub.core.state import StateView
from mcp_coder.hub.core.view_modes import VIEW_MODES
from mcp_coder.workflows.vscodeclaude.types import (
    SessionAssessment,
    StatusRow,
    VSCodeClaudeSession,
)
from tests.hub.builders import (
    NOW,
    issue_facts,
    make_catalogue,
    make_issue,
    make_linked_issue,
    make_ref,
    make_registry,
    select_all,
)

REGISTRY = make_registry("repo")
KEY1 = ("owner/repo", 1)
KEY2 = ("owner/repo", 2)
AGE: CellKey[timedelta] = CellKey("age")


@dataclass
class Calls:
    """Counts of the monkeypatched catalogue load and ``status_rows`` calls."""

    catalogue: int = 0
    status: int = 0
    rows: list[StatusRow] = field(default_factory=list)
    args: tuple[Any, ...] = ()
    kwargs: dict[str, Any] = field(default_factory=dict)


@pytest.fixture(name="calls")
def fixture_calls(monkeypatch: pytest.MonkeyPatch) -> Calls:
    """Replace the catalogue load and ``status_rows`` with counting fakes."""
    calls = Calls()

    def load() -> LabelCatalogue:
        calls.catalogue += 1
        return make_catalogue()

    def status_rows(*args: Any, **kwargs: Any) -> list[StatusRow]:
        calls.status += 1
        calls.args = args
        calls.kwargs = kwargs
        return list(calls.rows)

    monkeypatch.setattr(publish, "load_label_catalogue", load)
    monkeypatch.setattr(publish, "status_rows", status_rows)
    return calls


@dataclass(frozen=True)
class FakeContributor:
    """Contributor whose rule is a plain function."""

    name: str
    order: int
    fn: Callable[[RowFacts, AssessContext, RowDraft], None]

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Apply ``fn``."""
        self.fn(facts, ctx, draft)


def _status_from_labels(facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
    issue = facts.issue.value
    assert issue is not None
    draft.status = ctx.labels.status(issue["labels"][0]) if issue["labels"] else None
    if draft.status is not None:
        draft.category = draft.status.category


STATUS = FakeContributor("status", 100, _status_from_labels)


def _status_row(repo: str, number: int, folder: str | None = None) -> StatusRow:
    return StatusRow(repo, number, folder, "create", "status-01", "-", "-", "launch")


def _view(**overrides: Any) -> StateView:
    values: dict[str, Any] = {
        "issues": {},
        "row_facts": {},
        "global_facts": {},
        "memory": {},
        "sources": {},
        "cycles": {},
        "repo_fetched": {},
        "repo_errors": {},
    }
    values.update(overrides)
    return StateView(**values)


def _inputs(
    state: StateView,
    *,
    registry: RepoRegistry = REGISTRY,
    settings: Settings | None = None,
) -> PublishInputs:
    return PublishInputs(
        state=state,
        registry=registry,
        config_error=None,
        settings=settings if settings is not None else Settings({}),
        options=HubOptions(),
        now=NOW,
    )


def _registries(**overrides: Any) -> Registries:
    values: dict[str, Any] = {
        "selectors": [select_all()],
        "contributors": [],
        "view_modes": VIEW_MODES,
        "link_builders": [],
        "grouper": FlatGrouper(),
        "segments": [],
    }
    values.update(overrides)
    return Registries(**values)


def _session(folder: str, number: int) -> VSCodeClaudeSession:
    return {
        "folder": folder,
        "repo": "owner/repo",
        "issue_number": number,
        "status": "status-04:plan-review",
        "vscode_pid": None,
        "vscode_pid_create_time": None,
        "started_at": "2026-01-01T00:00:00Z",
        "is_intervention": False,
        "last_active": None,
        "last_active_rule": None,
    }


def test_pre_assess_passes_sessions_preview_and_to_be_deleted(calls: Calls) -> None:
    assessment_a = cast(SessionAssessment, "assessment-a")
    assessment_b = cast(SessionAssessment, "assessment-b")
    part_a = SessionPart(_session("/ws/repo_1", 1), assessment_a, False)
    part_b = SessionPart(_session("/ws/repo_2", 2), assessment_b, True)
    eligible = (("owner/repo", make_issue(3)),)
    preview = LaunchPreview(
        eligible=eligible,
        needs_branch=frozenset({("owner/repo", 3)}),
        untrusted=frozenset({("owner/repo", 4)}),
    )
    state = _view(
        row_facts={
            SESSIONS.name: {KEY1: Fact((part_a,), NOW), KEY2: Fact((part_b,), NOW)}
        },
        global_facts={"issue_cache": {LAUNCH_PREVIEW: Fact(preview, NOW)}},
    )
    calls.rows = [_status_row("owner/repo", 1)]
    assert pre_assess(state) == (_status_row("owner/repo", 1),)
    sessions, assessments, elig, needs, untrusted, deleted = calls.args
    assert sessions == [part_a.session, part_b.session]
    assert assessments == {"/ws/repo_1": assessment_a, "/ws/repo_2": assessment_b}
    assert elig == list(eligible)
    assert needs == {("owner/repo", 3)}
    assert untrusted == {("owner/repo", 4)}
    assert deleted == {"repo_2"}
    assert not calls.kwargs


def test_pre_assess_without_facts_uses_empty_inputs(calls: Calls) -> None:
    assert not pre_assess(_view())
    assert calls.args == ([], {}, [], set(), set(), set())


def test_one_catalogue_load_and_one_status_rows_call_per_publish(
    calls: Calls,
) -> None:
    seen: list[int] = []

    def builder(
        links: LinkIndex,
        issues: Any,
        catalogue: LabelCatalogue,
        registry: RepoRegistry,
    ) -> LinkIndex:
        del issues, catalogue, registry
        seen.append(calls.catalogue)
        return links

    builders: list[LinkIndexBuilder] = [builder, builder]
    registries = _registries(link_builders=builders, contributors=[STATUS])
    state = _view(issues=issue_facts(1, 2, 3))
    build_snapshot(_inputs(state), registries)
    assert (calls.catalogue, calls.status) == (1, 1)
    assert seen == [1, 1]
    build_snapshot(_inputs(state), registries)
    assert (calls.catalogue, calls.status) == (2, 2)


def test_footer_item_action_wins_over_the_segment_action(calls: Calls) -> None:
    del calls
    own = FooterSegment("own", 1, lambda _s: FooterItem("a", action="item"))
    inherited = FooterSegment("inherited", 2, lambda _s: FooterItem("b"), "left", "seg")
    both = FooterSegment(
        "both", 3, lambda _s: FooterItem("c", action="item"), "left", "seg"
    )
    snapshot, _ = build_snapshot(
        _inputs(_view()), _registries(segments=[own, inherited, both])
    )
    assert [item.action for item in snapshot.footer] == ["item", "seg", "item"]


def test_show_off_drops_repo_issues_and_rows(calls: Calls) -> None:
    del calls
    registry = make_registry("repo", "other")
    state = _view(issues={**issue_facts(1), **issue_facts(1, repo="owner/other")})
    settings = Settings({"repos": {"other": {"show": False}}})
    snapshot, _ = build_snapshot(
        _inputs(state, registry=registry, settings=settings), _registries()
    )
    assert set(snapshot.issues) == {KEY1}
    assert [row.key for row in snapshot.rows] == [KEY1]


def test_status_rows_fact_holds_raw_tuple_with_duplicates(calls: Calls) -> None:
    calls.rows = [
        _status_row("owner/repo", 1, "/ws/a"),
        _status_row("owner/repo", 1, "/ws/b"),
    ]
    snapshot, _ = build_snapshot(_inputs(_view(issues=issue_facts(1))), _registries())
    fact = snapshot.global_facts[STATUS_ROWS]
    assert fact.value == tuple(calls.rows)
    assert fact.fetched_at == NOW


def test_context_status_rows_keyed_canonically(calls: Calls) -> None:
    calls.rows = [
        _status_row("OWNER/Repo", 1, "/ws/first"),
        _status_row("owner/repo", 1, "/ws/second"),
        _status_row("someone/unknown", 9),
    ]
    seen: list[dict[IssueKey, StatusRow]] = []

    def record(_f: RowFacts, ctx: AssessContext, _d: RowDraft) -> None:
        seen.append(dict(ctx.status_rows))

    build_snapshot(
        _inputs(_view(issues=issue_facts(1))),
        _registries(contributors=[FakeContributor("rec", 1, record)]),
    )
    assert seen == [{KEY1: calls.rows[0]}]


def test_status_row_without_cached_issue_is_no_row(calls: Calls) -> None:
    calls.rows = [_status_row("owner/repo", 1), _status_row("owner/repo", 2)]
    selector = RowSelector(
        "active",
        10,
        frozenset({"active", "all"}),
        lambda _i, _f, _s, ctx: set(ctx.status_rows),
    )
    snapshot, _ = build_snapshot(
        _inputs(_view(issues=issue_facts(1))), _registries(selectors=[selector])
    )
    assert [row.key for row in snapshot.scope_rows] == [KEY1]


def test_scope_rows_keep_rows_the_filter_hides(calls: Calls) -> None:
    del calls
    issues = {
        KEY1: Fact(make_issue(1, labels=["status-02:awaiting-planning"]), NOW),
        KEY2: Fact(make_issue(2, labels=["status-04:plan-review"]), NOW),
    }
    settings = Settings({"filters": {"show_bot": False}})
    snapshot, _ = build_snapshot(
        _inputs(_view(issues=issues), settings=settings),
        _registries(contributors=[STATUS]),
    )
    assert {row.key for row in snapshot.scope_rows} == {KEY1, KEY2}
    assert [row.key for row in snapshot.rows] == [KEY2]
    assert [group.key for group in snapshot.groups] == [KEY2]


def test_favourite_label_never_triggers_a_session_or_bot_run(
    calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    del calls
    monkeypatch.setattr(publish, "load_label_catalogue", load_label_catalogue)
    issue = make_issue(1, labels=["status-01:created", "pinned"])
    registries = _registries(
        selectors=list(ROW_SELECTORS), contributors=list(CONTRIBUTORS)
    )
    snapshot, _ = build_snapshot(
        _inputs(_view(issues={KEY1: Fact(issue, NOW)})), registries
    )
    (row,) = snapshot.scope_rows
    assert row.selected_by == ("pinned",)
    assert row.context is True
    assert row.next_action == ""


def test_empty_link_index_without_builders(calls: Calls) -> None:
    del calls
    snapshot, _ = build_snapshot(_inputs(_view(issues=issue_facts(1))), _registries())
    assert snapshot.links == LinkIndex()


def _shape(node: GroupNode) -> tuple[int, frozenset[Any]]:
    """Return ``(number, {child shapes})``; sibling order is left out."""
    return node.key[1], frozenset(_shape(child) for child in node.children)


def test_work_group_grouper_nests_epic_sub_epic_and_tasks(calls: Calls) -> None:
    del calls
    repo = "owner/repo"
    linked = [
        make_linked_issue(repo, 1, sub_issues=[make_ref(repo, 2), make_ref(repo, 5)]),
        make_linked_issue(
            repo, 2, parent=(repo, 1), sub_issues=[make_ref(repo, 3), make_ref(repo, 4)]
        ),
        make_linked_issue(repo, 3, parent=(repo, 2)),
        make_linked_issue(repo, 4, parent=(repo, 2)),
        make_linked_issue(repo, 5, parent=(repo, 1)),
    ]
    issues = {key: Fact(issue, NOW) for key, issue in linked}
    registries = _registries(link_builders=LINK_INDEX_BUILDERS, grouper=GROUPER)
    snapshot, _ = build_snapshot(_inputs(_view(issues=issues)), registries)
    none: frozenset[Any] = frozenset()
    sub_shape = (2, frozenset({(3, none), (4, none)}))
    assert [_shape(node) for node in snapshot.groups] == [
        (1, frozenset({sub_shape, (5, none)}))
    ]
    top = snapshot.groups[0]
    assert top.row is not None and top.row.key == KEY1
    sub = next(child for child in top.children if child.key == KEY2)
    assert sub.row is not None and sub.label == "#2 Issue 2"


def test_first_seen_recorded_for_new_and_changed_status(calls: Calls) -> None:
    del calls
    issue = make_issue(1, labels=["status-04:plan-review"])
    issues = {KEY1: Fact(issue, NOW), KEY2: Fact(make_issue(2), NOW)}
    registries = _registries(contributors=[STATUS])
    _, first_seen = build_snapshot(_inputs(_view(issues=issues)), registries)
    assert first_seen == {
        KEY1: ("status-04:plan-review", NOW),
        KEY2: (None, NOW),
    }
    earlier = NOW - timedelta(hours=1)
    memory = {
        KEY1: RowMemory(status_first_seen_at=("status-04:plan-review", earlier)),
        KEY2: RowMemory(status_first_seen_at=(None, earlier)),
    }
    _, unchanged = build_snapshot(
        _inputs(_view(issues=issues, memory=memory)), registries
    )
    assert not unchanged
    changed_issue = make_issue(1, labels=["status-03:planning"])
    _, changed = build_snapshot(
        _inputs(
            _view(issues={**issues, KEY1: Fact(changed_issue, NOW)}, memory=memory)
        ),
        registries,
    )
    assert changed == {KEY1: ("status-03:planning", NOW)}


def test_contributor_treats_a_changed_status_as_just_seen(calls: Calls) -> None:
    del calls

    def age(facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        memory = ctx.memory.get(facts.key)
        stored = memory.status_first_seen_at if memory is not None else None
        name = draft.status.name if draft.status is not None else None
        if stored is not None and stored[0] == name:
            draft.set_cell(AGE, ctx.now - stored[1])
        else:
            draft.set_cell(AGE, timedelta(0))

    contributors: list[RowContributor] = [STATUS, FakeContributor("age", 200, age)]
    earlier = NOW - timedelta(hours=2)
    memory = {
        KEY1: RowMemory(status_first_seen_at=("status-02:awaiting-planning", earlier))
    }
    issue = make_issue(1, labels=["status-04:plan-review"])
    snapshot, first_seen = build_snapshot(
        _inputs(_view(issues={KEY1: Fact(issue, NOW)}, memory=memory)),
        _registries(contributors=contributors),
    )
    assert snapshot.scope_rows[0].cells.get(AGE) == timedelta(0)
    assert first_seen == {KEY1: ("status-04:plan-review", NOW)}


def test_each_column_filter_reads_its_own_column(calls: Calls) -> None:
    del calls
    title_column = dataclasses.replace(
        REPO_COLUMN,
        id="title",
        text=lambda row: row.title,
        filter_values=lambda row: (row.title,),
    )
    registry = make_registry("repo", "other")
    issues = {
        KEY1: Fact(make_issue(1, title="one"), NOW),
        ("owner/other", 2): Fact(make_issue(2, repo="owner/other", title="two"), NOW),
        (KEY1[0], 3): Fact(make_issue(3, title="three"), NOW),
    }
    settings = Settings({"column_filters": {"repo": ["other"], "title": ["three"]}})
    snapshot, _ = build_snapshot(
        _inputs(_view(issues=issues), registry=registry, settings=settings),
        _registries(columns=[REPO_COLUMN, title_column]),
    )
    assert [row.key for row in snapshot.rows] == [KEY1]
    assert len(snapshot.scope_rows) == 3
