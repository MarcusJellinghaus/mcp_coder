"""Tests for hub.core.publish: the pre-assess pass and ``build_snapshot``."""

from __future__ import annotations

import dataclasses
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any, cast

import pytest

from mcp_coder.hub.core import publish
from mcp_coder.hub.core.actions.base import Action, ActionContext
from mcp_coder.hub.core.assess import CONTRIBUTORS
from mcp_coder.hub.core.assess.base import RowContributor, RowDraft
from mcp_coder.hub.core.columns.basic import REPO_COLUMN
from mcp_coder.hub.core.footer.base import FooterSegment
from mcp_coder.hub.core.footer.basic import LAST_FETCH
from mcp_coder.hub.core.footer.launch_bot import LAUNCH_BOT_SEGMENT
from mcp_coder.hub.core.footer.sessions import SESSIONS_SEGMENT
from mcp_coder.hub.core.groups import FAVOURITES_KEY, FlatGrouper
from mcp_coder.hub.core.labels import LabelCatalogue, load_label_catalogue
from mcp_coder.hub.core.launch_notices import log_launch_changes
from mcp_coder.hub.core.links import LinkIndexBuilder
from mcp_coder.hub.core.memory import RowMemory
from mcp_coder.hub.core.model import (
    AssessContext,
    Attention,
    CellKey,
    CycleState,
    Fact,
    FooterItem,
    HubSnapshot,
    IssueKey,
    LinkIndex,
    RepoName,
    RowFacts,
    RowView,
)
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.publish import (
    STATUS_ROWS,
    PublishInputs,
    Registries,
    build_snapshot,
    footer_snapshot,
    pre_assess,
)
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.results import ActionResult
from mcp_coder.hub.core.rows import ROW_SELECTORS
from mcp_coder.hub.core.rows.base import RowSelector
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.issue_cache import LAUNCH_PREVIEW, ME, LaunchPreview
from mcp_coder.hub.core.sources.sessions import SESSIONS, SessionPart
from mcp_coder.hub.core.state import StateView
from mcp_coder.hub.core.view_modes import VIEW_MODES
from mcp_coder.workflows.vscodeclaude.types import (
    SessionAssessment,
    StatusRow,
    VSCodeClaudeSession,
)
from tests.hub.conftest import (
    NOW,
    issue_facts,
    make_catalogue,
    make_issue,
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
    assert calls.kwargs == {"repo_filter": None}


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
    issue = make_issue(1, labels=["status-01:created", "favourite"])
    registries = _registries(
        selectors=list(ROW_SELECTORS), contributors=list(CONTRIBUTORS)
    )
    snapshot, _ = build_snapshot(
        _inputs(_view(issues={KEY1: Fact(issue, NOW)})), registries
    )
    (row,) = snapshot.scope_rows
    assert row.selected_by == ("favourites",)
    assert row.context is True
    assert row.next_action == ""


def test_inline_action_set_from_registered_actions(calls: Calls) -> None:
    del calls
    seen: list[HubSnapshot] = []

    def applies(
        row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot
    ) -> bool:
        del row, repo
        seen.append(snapshot)
        return True

    def run(ctx: ActionContext, row: RowView | None) -> ActionResult:
        del ctx, row
        return ActionResult(ok=True)

    go = Action("go", "Go", 10, "row", applies=applies, run=run, inline=True)
    snapshot, _ = build_snapshot(
        _inputs(_view(issues=issue_facts(1, 2))), _registries(actions=[go])
    )
    assert [row.inline_action for row in snapshot.scope_rows] == ["go", "go"]
    assert seen
    for provisional in seen:
        assert provisional.issues == snapshot.issues
        assert provisional.links is snapshot.links
        assert provisional.global_facts is snapshot.global_facts
        assert provisional.scope_rows == () and provisional.rows == ()
        assert provisional.groups == ()


def test_inline_action_none_without_actions(calls: Calls) -> None:
    del calls
    snapshot, _ = build_snapshot(_inputs(_view(issues=issue_facts(1))), _registries())
    assert [row.inline_action for row in snapshot.scope_rows] == [None]


def _favourite_publish(
    monkeypatch: pytest.MonkeyPatch,
    issues: dict[IssueKey, Fact[Any]],
    settings: Settings,
) -> list[tuple[IssueKey, list[IssueKey]]]:
    """Publish with the bundled catalogue; return ``(key, child keys)`` per group."""
    monkeypatch.setattr(publish, "load_label_catalogue", load_label_catalogue)
    registries = _registries(
        selectors=[select_all("everything", 5), *ROW_SELECTORS],
        contributors=list(CONTRIBUTORS),
    )
    snapshot, _ = build_snapshot(
        _inputs(_view(issues=issues), settings=settings), registries
    )
    return [
        (group.key, [child.key for child in group.children])
        for group in snapshot.groups
    ]


def test_favourite_lifted_into_first_group_despite_show_unassigned_off(
    calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    del calls
    issues = {
        KEY1: Fact(make_issue(1, labels=["status-04:plan-review", "favourite"]), NOW),
        KEY2: Fact(make_issue(2, labels=["status-04:plan-review"]), NOW),
    }
    settings = Settings({"filters": {"show_unassigned": False}})
    groups = _favourite_publish(monkeypatch, issues, settings)
    assert groups == [(FAVOURITES_KEY, [KEY1])]


def test_no_favourites_group_without_favourite(
    calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    del calls
    issues = {KEY2: Fact(make_issue(2, labels=["status-04:plan-review"]), NOW)}
    groups = _favourite_publish(monkeypatch, issues, Settings({}))
    assert groups == [(KEY2, [])]


def _show_favourites_publish(
    monkeypatch: pytest.MonkeyPatch, show_favourites: bool
) -> list[tuple[IssueKey, list[IssueKey]]]:
    """Publish an active favourite plus a label-only and a local-only favourite."""
    key3, key4 = ("owner/repo", 3), ("owner/repo", 4)
    issues = {
        KEY1: Fact(make_issue(1, labels=["status-04:plan-review", "favourite"]), NOW),
        KEY2: Fact(make_issue(2, labels=["status-04:plan-review"]), NOW),
        key3: Fact(make_issue(3, labels=["status-01:created", "favourite"]), NOW),
        key4: Fact(make_issue(4, labels=["status-01:created"]), NOW),
    }
    settings = Settings(
        {
            "filters": {"show_favourites": show_favourites},
            "favourites": {"local": ["owner/repo#4"]},
        }
    )
    monkeypatch.setattr(publish, "load_label_catalogue", load_label_catalogue)
    registries = _registries(
        selectors=list(ROW_SELECTORS), contributors=list(CONTRIBUTORS)
    )
    snapshot, _ = build_snapshot(
        _inputs(_view(issues=issues), settings=settings), registries
    )
    return [
        (group.key, [child.key for child in group.children])
        for group in snapshot.groups
    ]


def test_show_favourites_on_lifts_every_favourite(
    calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    del calls
    groups = _show_favourites_publish(monkeypatch, True)
    assert groups[0][0] == FAVOURITES_KEY
    assert set(groups[0][1]) == {KEY1, ("owner/repo", 3), ("owner/repo", 4)}
    assert [key for key, _ in groups[1:]] == [KEY2]


def test_show_favourites_off_has_no_favourites_group(
    calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    del calls
    groups = _show_favourites_publish(monkeypatch, False)
    assert FAVOURITES_KEY not in [key for key, _ in groups]
    assert {key for key, _ in groups} == {KEY1, KEY2}


def test_empty_link_index_without_builders(calls: Calls) -> None:
    del calls
    snapshot, _ = build_snapshot(_inputs(_view(issues=issue_facts(1))), _registries())
    assert snapshot.links == LinkIndex()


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


def test_globals_me_footer_and_repo_states(calls: Calls) -> None:
    del calls
    registry = RepoRegistry(
        refs=make_registry("repo").refs, errors={RepoName("broken"): "no repo_url"}
    )
    seen_me: list[str | None] = []

    def record(_f: RowFacts, ctx: AssessContext, _d: RowDraft) -> None:
        seen_me.append(ctx.me)

    segments = [
        FooterSegment("second", 20, lambda s: FooterItem(f"{len(s.rows)} rows")),
        FooterSegment("hidden", 15, lambda _s: None),
        FooterSegment("first", 10, lambda _s: FooterItem("first")),
    ]
    state = _view(
        issues=issue_facts(1),
        global_facts={"issue_cache": {ME: Fact("alice", NOW)}},
        repo_fetched={RepoName("repo"): NOW},
    )
    snapshot, _ = build_snapshot(
        _inputs(state, registry=registry),
        _registries(segments=segments, contributors=[FakeContributor("me", 1, record)]),
    )
    assert seen_me == ["alice"]
    assert snapshot.global_facts[ME] == Fact("alice", NOW)
    assert [item.text for item in snapshot.footer] == ["first", "1 rows"]
    assert snapshot.repos[RepoName("repo")].last_fetched == NOW
    assert snapshot.repos[RepoName("broken")].error == "no repo_url"


def test_footer_items_carry_segment_id_and_zone(calls: Calls) -> None:
    del calls
    segments = [
        FooterSegment("right_one", 20, lambda _s: FooterItem("r", id="x"), "right"),
        FooterSegment("left_one", 10, lambda _s: FooterItem("l", "tip")),
        FooterSegment(
            "centre_one",
            15,
            lambda _s: FooterItem("c", attention=Attention.RED, zone="right"),
            "centre",
        ),
    ]
    snapshot, _ = build_snapshot(
        _inputs(_view(issues=issue_facts(1))), _registries(segments=segments)
    )
    assert snapshot.footer == (
        FooterItem("l", "tip", id="left_one", zone="left"),
        FooterItem("c", attention=Attention.RED, id="centre_one", zone="centre"),
        FooterItem("r", id="right_one", zone="right"),
    )


def _stale_state() -> StateView:
    """Issue 1 read 10 min ago, a fresh ``sessions`` part, an old ``me`` fact."""
    old = NOW - timedelta(minutes=10)
    return _view(
        issues=issue_facts(1, at=old),
        row_facts={"sessions": {KEY1: Fact((), NOW)}},
        global_facts={"issue_cache": {ME: Fact("me", old)}},
        cycles={"cyc": CycleState()},
        repo_fetched={RepoName("repo"): old},
    )


def test_staleness_filled_from_the_intervals(calls: Calls) -> None:
    del calls
    intervals = {"issue_cache": timedelta(minutes=1), "sessions": timedelta(minutes=1)}
    inputs = dataclasses.replace(_inputs(_stale_state()), intervals=intervals)
    snapshot, _ = build_snapshot(inputs, _registries())
    assert snapshot.rows[0].stale == {"issue", "me"}
    assert snapshot.repos[RepoName("repo")].stale is True
    assert snapshot.repos[RepoName("repo")].paused is False
    assert snapshot.paused_until is None
    assert snapshot.cycles["cyc"].paused_until is None


def test_stretched_interval_is_not_stale(calls: Calls) -> None:
    del calls
    intervals = {"issue_cache": timedelta(minutes=5), "sessions": timedelta(minutes=1)}
    inputs = dataclasses.replace(_inputs(_stale_state()), intervals=intervals)
    snapshot, _ = build_snapshot(inputs, _registries())
    assert snapshot.rows[0].stale == frozenset()
    assert snapshot.repos[RepoName("repo")].stale is False


def test_rate_limit_pause_clears_staleness(calls: Calls) -> None:
    del calls
    until = NOW + timedelta(minutes=5)
    inputs = dataclasses.replace(
        _inputs(_stale_state()),
        intervals={"issue_cache": timedelta(minutes=1)},
        paused_until=until,
    )
    snapshot, _ = build_snapshot(inputs, _registries())
    assert snapshot.rows[0].stale == frozenset()
    assert snapshot.repos[RepoName("repo")].stale is False
    assert snapshot.repos[RepoName("repo")].paused is True
    assert snapshot.paused_until == until
    assert snapshot.cycles["cyc"].paused_until == until


def test_hidden_repo_does_not_affect_repo_states_or_footer(calls: Calls) -> None:
    del calls
    registry = RepoRegistry(
        refs=make_registry("repo", "other").refs,
        errors={RepoName("gone"): "no repo_url"},
    )
    old = NOW - timedelta(minutes=30)
    state = _view(
        issues=issue_facts(1),
        repo_fetched={RepoName("repo"): NOW, RepoName("other"): old},
        repo_errors={RepoName("other"): "issue cache build failed"},
    )
    settings = Settings({"repos": {"other": {"show": False}, "gone": {"show": False}}})
    inputs = dataclasses.replace(
        _inputs(state, registry=registry, settings=settings),
        intervals={"issue_cache": timedelta(minutes=3)},
    )
    snapshot, _ = build_snapshot(inputs, _registries(segments=[LAST_FETCH]))
    assert set(snapshot.repos) == {RepoName("repo")}
    assert snapshot.repos[RepoName("repo")].stale is False
    (item,) = snapshot.footer
    assert item.attention is Attention.NONE
    assert item.text == f"Last fetch {NOW.astimezone():%H:%M}"
    assert "other" not in (item.tooltip or "")


LAUNCH_ON = Settings({"launch": {"bot": True, "interactive": True}})


def test_full_and_footer_only_publishes_carry_launch_repos(calls: Calls) -> None:
    del calls
    inputs = _inputs(_view(issues=issue_facts(1)), settings=LAUNCH_ON)
    registries = _registries(segments=[LAUNCH_BOT_SEGMENT, SESSIONS_SEGMENT])
    snapshot, _ = build_snapshot(inputs, registries)
    expected = {"interactive": (RepoName("repo"),), "bot": ()}
    assert snapshot.launch_repos == expected
    assert [item.text for item in snapshot.footer] == ["Bot · no repo enabled"]

    stale = dataclasses.replace(snapshot, launch_repos={}, footer=())
    refreshed = footer_snapshot(stale, inputs, registries)
    assert refreshed.launch_repos == expected
    assert [item.text for item in refreshed.footer] == ["Bot · no repo enabled"]


def test_config_error_gives_no_launch_repos(
    calls: Calls, caplog: pytest.LogCaptureFixture
) -> None:
    del calls
    inputs = dataclasses.replace(
        _inputs(_view(), registry=RepoRegistry(), settings=LAUNCH_ON),
        config_error="config.toml unreadable",
    )
    with caplog.at_level(logging.INFO, logger="mcp_coder.hub.bot"):
        snapshot, _ = build_snapshot(
            inputs, _registries(segments=[LAUNCH_BOT_SEGMENT, SESSIONS_SEGMENT])
        )
        # What the engine's publish worker does with each new snapshot.
        log_launch_changes({}, snapshot.launch_repos, inputs.registry, LAUNCH_ON)
    assert snapshot.launch_repos == {}
    assert all("no repo enabled" not in item.text for item in snapshot.footer)
    assert not [
        r
        for r in caplog.records
        if r.name == "mcp_coder.hub.bot" and r.levelno >= logging.WARNING
    ]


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
