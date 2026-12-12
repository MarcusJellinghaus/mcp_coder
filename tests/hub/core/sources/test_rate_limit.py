"""Tests for hub.core.sources.rate_limit: ``RateLimitSource.poll``."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from datetime import datetime, timedelta

import pytest

from mcp_coder.hub.core.model import Fact
from mcp_coder.hub.core.rate_budget import RATE_LIMIT
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources import rate_limit as rate_limit_module
from mcp_coder.hub.core.sources.base import PollContext
from mcp_coder.hub.core.sources.rate_limit import RateLimitSource
from mcp_coder.mcp_workspace_github import RateLimitStatus
from tests.hub.builders import NOW, make_registry, make_snapshot
from tests.hub.conftest import FakeClock

LOGGER = "mcp_coder.hub.core.sources.rate_limit"
RESET = NOW + timedelta(minutes=30)


def _status(
    remaining: int, limit: int = 5000, observed_at: datetime = NOW
) -> RateLimitStatus:
    return RateLimitStatus(limit, remaining, limit - remaining, RESET, observed_at)


class Record:
    """Scripted stand-in for ``get_rate_limit_status``."""

    def __init__(self) -> None:
        self.value: Mapping[str, RateLimitStatus] = {}

    def __call__(self) -> Mapping[str, RateLimitStatus]:
        return dict(self.value)


@pytest.fixture(name="record")
def fixture_record(monkeypatch: pytest.MonkeyPatch) -> Record:
    """Patch the MW3 record read of the source with a ``Record``."""
    fake = Record()
    monkeypatch.setattr(rate_limit_module, "get_rate_limit_status", fake)
    return fake


def _ctx() -> PollContext:
    return PollContext(
        repos=make_registry("repo"),
        settings=Settings({}),
        snapshot=make_snapshot(),
        active_keys=frozenset(),
        full=False,
    )


def test_source_attributes() -> None:
    source = RateLimitSource()
    assert source.name == "rate_limit"
    assert source.cost == "local"
    assert source.interval == timedelta(seconds=15)
    assert source.after == ()
    assert source.enabled(Settings({})) is True


def test_only_counted_resources_are_kept(record: Record) -> None:
    record.value = {
        "core": _status(4000),
        "graphql": _status(3000),
        "search": _status(10, limit=30),
    }

    result = RateLimitSource(clock=FakeClock()).poll(_ctx())

    fact = result.global_facts[RATE_LIMIT]
    assert fact.value == {"core": _status(4000), "graphql": _status(3000)}
    assert not result.facts


def test_fetched_at_is_the_poll_time(record: Record) -> None:
    record.value = {"core": _status(4000, observed_at=NOW - timedelta(minutes=10))}

    result = RateLimitSource(clock=FakeClock()).poll(_ctx())

    assert result.global_facts[RATE_LIMIT].fetched_at == NOW


def test_empty_record_gives_empty_fact(record: Record) -> None:
    result = RateLimitSource(clock=FakeClock()).poll(_ctx())

    assert result.global_facts == {RATE_LIMIT: Fact({}, NOW)}


def test_factor_change_is_logged_once(
    record: Record, caplog: pytest.LogCaptureFixture
) -> None:
    source = RateLimitSource(clock=FakeClock())
    caplog.set_level(logging.INFO, logger=LOGGER)

    for remaining in (3000, 1500, 1500, 100, 100, 3000):
        record.value = {"core": _status(remaining)}
        source.poll(_ctx())

    lines = [r for r in caplog.records if r.name == LOGGER]
    assert [r.levelno for r in lines] == [logging.INFO] * 3
    messages = [r.getMessage() for r in lines]
    assert "2x" in messages[0]
    assert "paused until reset" in messages[1]
    assert "1x" in messages[2]
