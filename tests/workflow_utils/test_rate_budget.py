"""Tests for workflow_utils.rate_budget: budget tiers and the UTC rule."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta, timezone

import pytest

from mcp_coder.mcp_workspace_github import RateLimitStatus
from mcp_coder.workflow_utils.rate_budget import as_utc, lowest_ratio, stretch_factor

NOW = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)
RESET = NOW + timedelta(minutes=10)


def _status(
    remaining: int,
    limit: int = 5000,
    reset_at: datetime = RESET,
    observed_at: datetime = NOW,
) -> RateLimitStatus:
    return RateLimitStatus(limit, remaining, limit - remaining, reset_at, observed_at)


@pytest.mark.parametrize(
    ("remaining", "expected"),
    [
        (2500, 1.0),
        (2499, 2.0),
        (1500, 2.0),
        (1000, 2.0),
        (999, 4.0),
        (500, 4.0),
        (250, 4.0),
        (249, None),
        (100, None),
    ],
)
def test_stretch_factor_tiers(remaining: int, expected: float | None) -> None:
    assert stretch_factor({"core": _status(remaining)}, NOW) == expected


@pytest.mark.parametrize(
    "reset_at", [NOW, NOW - timedelta(minutes=1)], ids=["reset-now", "reset-past"]
)
def test_expired_record_counts_as_full_budget(reset_at: datetime) -> None:
    assert stretch_factor({"core": _status(100, reset_at=reset_at)}, NOW) == 1.0


@pytest.mark.parametrize(
    "status",
    [None, {}, {"core": _status(0, limit=0)}],
    ids=["none", "empty", "limit-zero"],
)
def test_unknown_budget_keeps_interval(
    status: Mapping[str, RateLimitStatus] | None,
) -> None:
    assert stretch_factor(status, NOW) == 1.0
    assert lowest_ratio(status, NOW) is None


def test_unknown_resource_is_ignored() -> None:
    status = {"core": _status(0, limit=0), "graphql": _status(500)}

    assert stretch_factor(status, NOW) == 4.0


def test_lowest_ratio_decides() -> None:
    status = {"core": _status(1500), "graphql": _status(500)}

    low = lowest_ratio(status, NOW)

    assert low is not None
    assert low[0] == "graphql"
    assert stretch_factor(status, NOW) == 4.0


def test_expired_resource_counts_as_full() -> None:
    status = {
        "core": _status(50, reset_at=NOW - timedelta(seconds=1)),
        "graphql": _status(1500),
    }

    low = lowest_ratio(status, NOW)

    assert low is not None
    assert low[0] == "graphql"
    assert stretch_factor(status, NOW) == 2.0


@pytest.mark.parametrize(
    "when",
    [
        datetime(2026, 5, 1, 12, 0),
        datetime(2026, 5, 1, 14, 0, tzinfo=timezone(timedelta(hours=2))),
        datetime(2026, 5, 1, 12, 0, tzinfo=UTC),
    ],
    ids=["naive", "other-zone", "utc"],
)
def test_as_utc(when: datetime) -> None:
    result = as_utc(when)

    assert result == NOW
    assert result.tzinfo is UTC
