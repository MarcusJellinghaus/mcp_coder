"""Fakes and fixtures shared by the ``launch_bot`` cycle tests."""

from __future__ import annotations

import logging
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from typing import Any

import pytest

from mcp_coder.hub.core.cycles import bot_config, launch_bot
from mcp_coder.hub.core.cycles.bot_summary import BOT_SUMMARY, BotSummary
from mcp_coder.hub.core.results import CycleResult
from mcp_coder.workflows.coordinator.cycle import (
    DispatchCycleResult,
    DispatchRecord,
)

BOT_LOGGER = "mcp_coder.hub.bot"
CLIENT = object()
START = datetime(2026, 1, 1, 11, 0, tzinfo=UTC)


class Clock:
    """Replaces ``launch_bot._now``; the test moves it by hand."""

    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture(name="clock")
def fixture_clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    """A hand-moved clock for the cycle, at ``START``."""
    clock = Clock()
    monkeypatch.setattr(launch_bot, "_now", clock)
    return clock


class FakeDispatch:
    """Records each call; returns or raises the scripted outcomes in order.

    Each call first appends ``records`` to the call's ``records`` list.
    """

    def __init__(
        self,
        *outcomes: DispatchCycleResult | Exception,
        records: Sequence[DispatchRecord] = (),
    ) -> None:
        self.outcomes = list(outcomes)
        self.records = list(records)
        self.calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []

    def __call__(self, *args: Any, **kwargs: Any) -> DispatchCycleResult:
        self.calls.append((args, kwargs))
        kwargs["records"].extend(self.records)
        outcome = (
            self.outcomes.pop(0)
            if self.outcomes
            else DispatchCycleResult(started=0, failed=False)
        )
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeClientFactory:
    """Returns ``CLIENT`` or raises ``error``; counts the calls."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls = 0

    def __call__(self) -> Any:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return CLIENT


def bot_messages(log: pytest.LogCaptureFixture) -> list[tuple[int, str]]:
    """Return ``(level, message)`` of the records on ``mcp_coder.hub.bot``."""
    return [(r.levelno, r.getMessage()) for r in log.records if r.name == BOT_LOGGER]


def _summary(result: CycleResult) -> Any:
    return result.global_facts[BOT_SUMMARY].value


def _failed(detail: str) -> BotSummary:
    return BotSummary("failed", detail=detail)


@pytest.fixture(name="config_errors")
def fixture_config_errors(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """Per-repo scripted ``validate_repo_config`` errors; delay is 7 s."""
    errors: dict[str, str] = {}

    def load(repo: str) -> dict[str, Any]:
        return {"repo": repo}

    def validate(repo: str, config: dict[str, Any]) -> None:
        assert config == {"repo": repo}
        if repo in errors:
            raise ValueError(errors[repo])

    monkeypatch.setattr(bot_config, "load_repo_config", load)
    monkeypatch.setattr(bot_config, "validate_repo_config", validate)
    monkeypatch.setattr(launch_bot, "get_dispatch_delay_seconds", lambda: 7)
    return errors


@pytest.fixture(name="bot_log")
def fixture_bot_log(
    caplog: pytest.LogCaptureFixture,
) -> Iterator[pytest.LogCaptureFixture]:
    """Capture ``mcp_coder.hub.bot`` at INFO; the level is restored after."""
    logger = logging.getLogger(BOT_LOGGER)
    old = logger.level
    caplog.set_level(logging.INFO, logger=BOT_LOGGER)
    yield caplog
    logger.setLevel(old)
