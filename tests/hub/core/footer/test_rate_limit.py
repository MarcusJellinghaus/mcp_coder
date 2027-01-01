"""Tests for hub.core.footer.rate_limit: the GitHub budget segment."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta

import pytest

from mcp_coder.hub.core.footer.rate_limit import (
    RATE_LIMIT_SEGMENT,
    _duration,
    render_rate_limit,
)
from mcp_coder.hub.core.model import Attention, Fact, FooterItem, HubSnapshot
from mcp_coder.hub.core.rate_budget import RATE_LIMIT
from mcp_coder.mcp_workspace_github import RateLimitStatus
from tests.hub.builders import NOW, make_config_problem, make_snapshot

RESET = NOW + timedelta(minutes=30)


def _hhmm(when: datetime) -> str:
    return f"{when.astimezone():%H:%M}"


def _status(
    remaining: int,
    limit: int = 5000,
    reset_at: datetime = RESET,
    observed_at: datetime = NOW - timedelta(minutes=2),
) -> RateLimitStatus:
    return RateLimitStatus(limit, remaining, limit - remaining, reset_at, observed_at)


def _snapshot(status: Mapping[str, RateLimitStatus] | None) -> HubSnapshot:
    if status is None:
        return make_snapshot(taken_at=NOW)
    return make_snapshot(global_facts={RATE_LIMIT: Fact(status, NOW)}, taken_at=NOW)


def _tooltip(item: FooterItem | None) -> list[str]:
    assert item is not None
    assert item.tooltip is not None
    return item.tooltip.splitlines()


def test_segment_id_and_order() -> None:
    assert RATE_LIMIT_SEGMENT.id == "rate_limit"
    assert RATE_LIMIT_SEGMENT.order == 30
    assert RATE_LIMIT_SEGMENT.zone == "left"
    assert RATE_LIMIT_SEGMENT.render is render_rate_limit


@pytest.mark.parametrize("status", [None, {}], ids=["no-fact", "empty"])
def test_unknown_budget(status: Mapping[str, RateLimitStatus] | None) -> None:
    item = render_rate_limit(_snapshot(status))
    assert item is not None
    assert item.text == "GitHub unknown"
    assert item.attention is Attention.NONE
    assert "core: unknown" in _tooltip(item)
    assert "graphql: unknown" in _tooltip(item)


def test_normal_budget() -> None:
    item = render_rate_limit(_snapshot({"core": _status(3120)}))
    assert item is not None
    assert item.text == f"GitHub 3 120/5 000 · resets {_hhmm(RESET)}"
    assert item.attention is Attention.NONE


def test_lower_ratio_decides() -> None:
    graphql_reset = NOW + timedelta(minutes=45)
    item = render_rate_limit(
        _snapshot(
            {
                "core": _status(3000),
                "graphql": _status(1500, reset_at=graphql_reset),
            }
        )
    )
    assert item is not None
    assert item.text == f"GitHub 1 500/5 000 · resets {_hhmm(graphql_reset)}"


@pytest.mark.parametrize(
    ("remaining", "attention"),
    [(1500, Attention.NONE), (500, Attention.YELLOW)],
    ids=["30pct", "10pct"],
)
def test_attention_tiers(remaining: int, attention: Attention) -> None:
    item = render_rate_limit(_snapshot({"core": _status(remaining)}))
    assert item is not None
    assert item.attention is attention


def test_paused_budget_is_red() -> None:
    item = render_rate_limit(_snapshot({"core": _status(100)}))
    assert item is not None
    assert item.text == f"GitHub budget low — polls paused until {_hhmm(RESET)}"
    assert item.attention is Attention.RED
    assert _tooltip(item)[-1] == f"polls paused until {_hhmm(RESET)}"


def test_tooltip_at_30_percent() -> None:
    item = render_rate_limit(
        _snapshot({"core": _status(1500), "graphql": _status(4000)})
    )
    assert _tooltip(item) == [
        f"core: 1 500/5 000 · resets {_hhmm(RESET)} · as of 2 min ago",
        f"graphql: 4 000/5 000 · resets {_hhmm(RESET)} · as of 2 min ago",
        "polls every 140 s instead of 70 s",
    ]


def test_tooltip_at_full_budget() -> None:
    item = render_rate_limit(_snapshot({"core": _status(4000)}))
    assert _tooltip(item) == [
        f"core: 4 000/5 000 · resets {_hhmm(RESET)} · as of 2 min ago",
        "graphql: unknown",
        "polls every 70 s",
    ]


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(180, "3 min"), (70, "70 s"), (140, "140 s")],
)
def test_duration(seconds: float, expected: str) -> None:
    assert _duration(seconds) == expected


def test_tooltip_limit_zero_is_unknown() -> None:
    item = render_rate_limit(
        _snapshot({"core": _status(4000), "graphql": _status(0, limit=0)})
    )
    assert "graphql: unknown" in _tooltip(item)


def test_expired_reset() -> None:
    past = NOW - timedelta(minutes=1)
    item = render_rate_limit(_snapshot({"core": _status(100, reset_at=past)}))
    assert item is not None
    assert item.text == "GitHub budget reset"
    assert item.attention is Attention.NONE
    assert _tooltip(item) == [
        "core: budget reset",
        "graphql: unknown",
        "polls every 70 s",
    ]
    for shown in (item.text, *_tooltip(item)):
        assert "100" not in shown
        assert _hhmm(past) not in shown


def test_hidden_during_rate_limit_pause() -> None:
    snapshot = make_snapshot(
        global_facts={RATE_LIMIT: Fact({"core": _status(3988)}, NOW)},
        taken_at=NOW,
        paused_until=RESET,
    )
    assert render_rate_limit(snapshot) is None


def test_shown_during_pause_when_config_error_wins() -> None:
    status = {"core": _status(3988)}
    paused = make_snapshot(
        global_facts={RATE_LIMIT: Fact(status, NOW)},
        taken_at=NOW,
        paused_until=RESET,
        config_error=make_config_problem(),
    )
    item = render_rate_limit(paused)
    assert item is not None
    assert item == render_rate_limit(_snapshot(status))
    assert item.text == f"GitHub 3 988/5 000 · resets {_hhmm(RESET)}"
