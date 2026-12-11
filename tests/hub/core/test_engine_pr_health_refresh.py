"""Tests for hub.core.engine: a ``prs.unlinked`` change refreshes ``pr_health``."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.sources.pr_health import SOURCE_NAME as PR_HEALTH
from tests.hub.conftest import EngineFactory, FakeSource


def _engine(
    factory: EngineFactory,
    monkeypatch: pytest.MonkeyPatch,
    sources: list[FakeSource],
) -> tuple[HubEngine, list[Any]]:
    """Return a started engine whose ``refresh`` records its source argument.

    ``start`` attaches the settings change callback; calls made while starting
    are dropped.
    """
    engine = factory(sources=sources)
    calls: list[Any] = []

    def record(source: str | None = None, full: bool = False) -> None:
        del full
        calls.append(source)

    monkeypatch.setattr(engine, "refresh", record)
    engine.start()
    calls.clear()
    return engine, calls


def test_unlinked_change_refreshes_pr_health(
    engine_factory: EngineFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine, calls = _engine(engine_factory, monkeypatch, [FakeSource(PR_HEALTH)])
    engine.settings.update("prs.unlinked", lambda _: "all")
    assert calls == [PR_HEALTH]


def test_other_path_does_not_refresh_pr_health(
    engine_factory: EngineFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine, calls = _engine(engine_factory, monkeypatch, [FakeSource(PR_HEALTH)])
    engine.settings.update("filters.show_bot", lambda _: False)
    assert PR_HEALTH not in calls


def test_unlinked_change_without_pr_health_source_refreshes_nothing(
    engine_factory: EngineFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine, calls = _engine(engine_factory, monkeypatch, [FakeSource("src")])
    engine.settings.update("prs.unlinked", lambda _: "none")
    assert not calls
