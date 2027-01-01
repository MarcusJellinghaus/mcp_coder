"""Tests for hub.core.footer.basic.

Segments: ``last_fetch``, ``engine_state``, ``settings_notice``, ``kept_merged``.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pytest

from mcp_coder.hub.core import footer, sources
from mcp_coder.hub.core.app import build_engine
from mcp_coder.hub.core.footer.base import FooterSegment
from mcp_coder.hub.core.footer.basic import (
    ENGINE_STATE,
    KEPT_MERGED_SEGMENT,
    LAST_FETCH,
    SETTINGS_NOTICE,
    render_engine_state,
    render_kept_merged,
    render_last_fetch,
    render_settings_notice,
)
from mcp_coder.hub.core.footer.filters import (
    FILTERS_ACTIVE_SEGMENT,
    HIDDEN_BY_SHOW_SEGMENT,
)
from mcp_coder.hub.core.footer.jenkins import (
    AGENTS_OFFLINE_SEGMENT,
    CPU_SEGMENT,
    EXECUTORS_SEGMENT,
)
from mcp_coder.hub.core.footer.launch_bot import LAUNCH_BOT_SEGMENT
from mcp_coder.hub.core.footer.rate_limit import RATE_LIMIT_SEGMENT
from mcp_coder.hub.core.footer.repo_alerts import REPO_ALERTS_SEGMENT
from mcp_coder.hub.core.footer.sessions import SESSIONS_SEGMENT
from mcp_coder.hub.core.model import (
    CONFIG_ERROR_ACTION,
    Attention,
    ConfigProblem,
    Fact,
    FooterItem,
    HubSnapshot,
    RepoName,
    RepoState,
    RowView,
    SourceState,
)
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.rate_budget import RATE_LIMIT
from mcp_coder.hub.core.settings import SettingsLoadProblem
from mcp_coder.mcp_workspace_github import RateLimitStatus
from tests.hub.builders import (
    DEFAULT_REPO,
    NOW,
    make_config_problem,
    make_registry,
    make_row,
    make_snapshot,
)
from tests.hub.fakes import wait_for

EARLIER = NOW - timedelta(minutes=30)
KEPT = ("kept_merged",)


def _hhmm(when: datetime) -> str:
    return f"{when.astimezone():%H:%M}"


def _repos(**states: RepoState) -> dict[RepoName, RepoState]:
    return {RepoName(name): state for name, state in states.items()}


def test_last_fetch_without_repos_is_hidden() -> None:
    assert render_last_fetch(make_snapshot()) is None


def test_last_fetch_all_fetched() -> None:
    snapshot = make_snapshot(
        repos=_repos(a=RepoState(last_fetched=NOW), b=RepoState(last_fetched=EARLIER))
    )
    item = render_last_fetch(snapshot)
    assert item == FooterItem(
        f"Last fetch {_hhmm(EARLIER)}",
        f"a: {_hhmm(NOW)}\nb: {_hhmm(EARLIER)}",
        Attention.NONE,
    )


def test_last_fetch_never() -> None:
    item = render_last_fetch(make_snapshot(repos=_repos(a=RepoState())))
    assert item == FooterItem("Last fetch never", "a: never", Attention.NONE)


def test_last_fetch_stale_is_yellow() -> None:
    snapshot = make_snapshot(
        repos=_repos(
            a=RepoState(last_fetched=NOW), b=RepoState(last_fetched=EARLIER, stale=True)
        )
    )
    item = render_last_fetch(snapshot)
    assert item is not None
    assert item.attention is Attention.YELLOW
    assert item.tooltip == f"a: {_hhmm(NOW)}\nb: {_hhmm(EARLIER)} (stale)"


def test_last_fetch_error_is_red() -> None:
    snapshot = make_snapshot(
        repos=_repos(
            a=RepoState(last_fetched=NOW, stale=True),
            b=RepoState(error="repo_url missing"),
        )
    )
    item = render_last_fetch(snapshot)
    assert item is not None
    assert item.attention is Attention.RED
    assert item.text == f"Last fetch {_hhmm(NOW)}"
    assert item.tooltip == f"a: {_hhmm(NOW)} (stale)\nb: never — repo_url missing"


@pytest.mark.parametrize(
    ("line", "text"),
    [
        (7, "config error: config.toml line 7"),
        (None, "config error: config.toml"),
    ],
    ids=["line", "no-line"],
)
def test_engine_state_config_error(line: int | None, text: str) -> None:
    problem = make_config_problem("config.toml: bad syntax", line)
    snapshot = make_snapshot(config_error=problem, paused_until=NOW, repos={})
    assert render_engine_state(snapshot) == FooterItem(
        text,
        "config.toml: bad syntax\n\nClick for details",
        Attention.DARK_RED,
        action=CONFIG_ERROR_ACTION,
    )


def test_engine_state_pause() -> None:
    snapshot = make_snapshot(
        paused_until=NOW, sources={"issue_cache": SourceState(last_error="boom")}
    )
    item = render_engine_state(snapshot)
    assert item is not None
    assert item.text == f"GitHub paused until {_hhmm(NOW)}"
    assert item.attention is Attention.RED
    assert item.action is None


RESET = NOW + timedelta(minutes=30)
PAUSED_UNTIL = NOW + timedelta(minutes=5)


def _status(
    remaining: int, limit: int = 5000, reset_at: datetime = RESET
) -> RateLimitStatus:
    return RateLimitStatus(
        limit, remaining, limit - remaining, reset_at, NOW - timedelta(minutes=2)
    )


def _budget_snapshot(
    status: dict[str, RateLimitStatus],
    *,
    paused_until: datetime | None = None,
    config_error: ConfigProblem | None = None,
) -> HubSnapshot:
    return make_snapshot(
        global_facts={RATE_LIMIT: Fact(status, NOW)},
        taken_at=NOW,
        paused_until=paused_until,
        config_error=config_error,
    )


def test_engine_state_pause_tooltip_lists_resources() -> None:
    snapshot = _budget_snapshot(
        {"core": _status(3988), "graphql": _status(4500)}, paused_until=PAUSED_UNTIL
    )
    item = render_engine_state(snapshot)
    assert item is not None
    assert item.tooltip is not None
    lines = item.tooltip.splitlines()
    assert lines == [
        f"GitHub rate limit: GitHub sources and cycles resume at {_hhmm(PAUSED_UNTIL)}",
        f"core: 3 988/5 000 · resets {_hhmm(RESET)} · as of 2 min ago",
        f"graphql: 4 500/5 000 · resets {_hhmm(RESET)} · as of 2 min ago",
    ]
    assert not any("polls every" in line for line in lines)


def test_engine_state_pause_tooltip_missing_and_expired() -> None:
    past = NOW - timedelta(minutes=1)
    snapshot = _budget_snapshot(
        {"core": _status(100, reset_at=past)}, paused_until=PAUSED_UNTIL
    )
    item = render_engine_state(snapshot)
    assert item is not None
    assert item.tooltip is not None
    assert item.tooltip.splitlines()[1:] == [
        "core: budget reset",
        "graphql: unknown",
    ]


@pytest.mark.parametrize(
    ("paused_until", "config_error", "engine_text", "budget_shown"),
    [
        (PAUSED_UNTIL, None, f"GitHub paused until {_hhmm(PAUSED_UNTIL)}", False),
        (PAUSED_UNTIL, make_config_problem(), "config error: config.toml", True),
        (None, None, None, True),
    ],
    ids=["pause", "pause-and-config-error", "no-pause"],
)
def test_whole_footer_describes_github_once(
    paused_until: datetime | None,
    config_error: ConfigProblem | None,
    engine_text: str | None,
    budget_shown: bool,
) -> None:
    snapshot = _budget_snapshot(
        {"core": _status(3988)}, paused_until=paused_until, config_error=config_error
    )
    items = {s.id: s.render(snapshot) for s in footer.SEGMENTS}
    engine = items["engine_state"]
    if engine_text is None:
        assert engine is None
    else:
        assert engine is not None
        assert engine.text == engine_text
    budget = items["rate_limit"]
    if budget_shown:
        assert budget is not None
        assert "GitHub 3 988/5 000" in budget.text
    else:
        assert budget is None


def test_engine_state_source_errors() -> None:
    snapshot = make_snapshot(
        sources={
            "issue_cache": SourceState(last_error="boom"),
            "sessions": SourceState(last_error="no file"),
            "ok": SourceState(last_ok=NOW),
        }
    )
    item = render_engine_state(snapshot)
    assert item == FooterItem(
        "2 source error(s)", "issue_cache: boom\nsessions: no file", Attention.YELLOW
    )
    assert item is not None and item.action is None


def test_engine_state_healthy_is_hidden() -> None:
    snapshot = make_snapshot(sources={"issue_cache": SourceState(last_ok=NOW)})
    assert render_engine_state(snapshot) is None


def test_settings_notice_hidden_without_problem() -> None:
    assert render_settings_notice(make_snapshot()) is None


def test_settings_notice_restored() -> None:
    problem = SettingsLoadProblem(
        "restored", Path("hub.json"), "Expecting value", EARLIER
    )
    item = render_settings_notice(make_snapshot(settings_problem=problem))
    assert item == FooterItem(problem.text(), problem.details(), Attention.YELLOW)
    assert item is not None
    assert "restored from backup of" in item.text


def test_settings_notice_defaults() -> None:
    problem = SettingsLoadProblem("defaults", Path("hub.json"), "Expecting value", None)
    item = render_settings_notice(make_snapshot(settings_problem=problem))
    assert item == FooterItem(problem.text(), problem.details(), Attention.YELLOW)
    assert item is not None
    assert "Launch bot and Launch interactive are off" in item.text


def _row(number: int, selected_by: tuple[str, ...]) -> RowView:
    return make_row(
        key=(DEFAULT_REPO, number),
        url=f"https://github.com/{DEFAULT_REPO}/issues/{number}",
        selected_by=selected_by,
        context="active" not in selected_by,
    )


def test_kept_merged_counts_kept_scope_rows() -> None:
    rows = [_row(1, KEPT), _row(2, KEPT), _row(3, ("active",))]
    item = render_kept_merged(make_snapshot(rows=rows))
    assert item == FooterItem(
        "merged: 2",
        "Issues merged during this hub run — View → Clear merged rows removes them",
        Attention.NONE,
    )


def test_kept_merged_hidden_without_kept_rows() -> None:
    snapshot = make_snapshot(rows=[_row(1, ("active",))])
    assert render_kept_merged(snapshot) is None


def test_kept_merged_counts_rows_hidden_from_view() -> None:
    kept = _row(1, KEPT)
    active = _row(2, ("active",))
    snapshot = make_snapshot(rows=[active], scope_rows=(kept, active))
    item = render_kept_merged(snapshot)
    assert item is not None
    assert item.text == "merged: 1"


def test_kept_merged_ignores_rows_active_also_picked() -> None:
    snapshot = make_snapshot(rows=[_row(1, ("active", "kept_merged"))])
    assert render_kept_merged(snapshot) is None


def test_segments_registered_in_order() -> None:
    assert footer.SEGMENTS == [
        LAST_FETCH,
        ENGINE_STATE,
        SETTINGS_NOTICE,
        RATE_LIMIT_SEGMENT,
        KEPT_MERGED_SEGMENT,
        REPO_ALERTS_SEGMENT,
        SESSIONS_SEGMENT,
        LAUNCH_BOT_SEGMENT,
        EXECUTORS_SEGMENT,
        AGENTS_OFFLINE_SEGMENT,
        CPU_SEGMENT,
        FILTERS_ACTIVE_SEGMENT,
        HIDDEN_BY_SHOW_SEGMENT,
    ]
    assert [s.id for s in footer.SEGMENTS] == [
        "last_fetch",
        "engine_state",
        "settings_notice",
        "rate_limit",
        "kept_merged",
        "repo_alerts",
        "sessions",
        "launch_bot",
        "executors",
        "agents_offline",
        "cpu",
        "filters_active",
        "hidden_by_show",
    ]


def test_segment_orders_are_distinct_and_zones_as_listed() -> None:
    orders = [s.order for s in footer.SEGMENTS]
    assert len(orders) == len(set(orders))
    assert [(s.id, s.order, s.zone) for s in footer.SEGMENTS] == [
        ("last_fetch", 10, "left"),
        ("engine_state", 20, "left"),
        ("settings_notice", 25, "left"),
        ("rate_limit", 30, "left"),
        ("kept_merged", 32, "left"),
        ("repo_alerts", 33, "left"),
        ("sessions", 35, "centre"),
        ("launch_bot", 40, "centre"),
        ("executors", 45, "centre"),
        ("agents_offline", 46, "centre"),
        ("cpu", 50, "right"),
        ("filters_active", 60, "right"),
        ("hidden_by_show", 61, "right"),
    ]


def test_segment_zone_defaults_to_left() -> None:
    segment = FooterSegment("probe", 5, lambda _s: None)
    assert segment.zone == "left"
    assert segment.action is None
    assert FooterItem("text") == FooterItem("text", None, Attention.NONE, "", "left")
    assert FooterItem("text").action is None


def test_fake_segment_appears_in_snapshot_footer(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def render(snapshot: HubSnapshot) -> FooterItem:
        return FooterItem(f"{len(snapshot.repos)} repo(s)")

    fake = FooterSegment("probe", 5, render)
    monkeypatch.setattr(footer, "SEGMENTS", [*footer.SEGMENTS, fake])
    monkeypatch.setattr(sources, "SOURCES", [])
    seen: list[HubSnapshot] = []
    engine = build_engine(
        HubOptions(),
        seen.append,
        settings_path=tmp_path / "hub.json",
        registry_provider=lambda: (make_registry("repo"), None),
    )
    try:
        engine.start()
        wait_for(lambda: bool(seen))
        items = seen[-1].footer
        assert items[0] == FooterItem("1 repo(s)", id="probe")
        assert items[1].text == "Last fetch never"
    finally:
        engine.stop()
