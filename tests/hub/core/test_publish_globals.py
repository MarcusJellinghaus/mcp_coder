"""Tests for hub.core.publish: globals, footer, staleness and launch repos of the snapshot."""

from __future__ import annotations

import dataclasses
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

import pytest

from mcp_coder.config.label_config import LabelCatalogue
from mcp_coder.hub.core import publish
from mcp_coder.hub.core.assess.base import RowDraft
from mcp_coder.hub.core.footer.base import FooterSegment
from mcp_coder.hub.core.footer.basic import LAST_FETCH
from mcp_coder.hub.core.footer.launch_bot import LAUNCH_BOT_SEGMENT
from mcp_coder.hub.core.footer.sessions import SESSIONS_SEGMENT
from mcp_coder.hub.core.groups import FlatGrouper
from mcp_coder.hub.core.launch_notices import log_launch_changes
from mcp_coder.hub.core.model import (
    AssessContext,
    Attention,
    CycleState,
    Fact,
    FooterItem,
    RepoName,
    RowFacts,
)
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.publish import (
    PublishInputs,
    Registries,
    build_snapshot,
    footer_snapshot,
)
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.issue_cache import ME
from mcp_coder.hub.core.state import StateView
from mcp_coder.hub.core.view_modes import VIEW_MODES
from mcp_coder.workflows.vscodeclaude.types import (
    StatusRow,
)
from tests.hub.builders import (
    NOW,
    issue_facts,
    make_catalogue,
    make_config_problem,
    make_registry,
    select_all,
)

REGISTRY = make_registry("repo")
KEY1 = ("owner/repo", 1)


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
        config_error=make_config_problem(),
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
