"""Qt-free tests for ``hub.ui.base``: engine Protocol conformance, ``--no-launch`` rule."""

from __future__ import annotations

from pathlib import Path

import pytest

from mcp_coder.hub.ui.base import HubEngineLike, locked_by_no_launch
from tests.hub.conftest import EngineFactory, FakeEngine


def _accepts(engine: HubEngineLike) -> HubEngineLike:
    return engine


def test_fake_engine_satisfies_protocol(tmp_path: Path) -> None:
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    assert _accepts(engine) is engine


def test_hub_engine_satisfies_protocol(engine_factory: EngineFactory) -> None:
    engine = engine_factory()
    assert _accepts(engine) is engine


@pytest.mark.parametrize(
    "key",
    ["launch.interactive", "launch.bot", "repos.x.interactive", "repos.x.bot"],
)
def test_launch_keys_are_locked(key: str) -> None:
    assert locked_by_no_launch(key) is True


@pytest.mark.parametrize(
    "key", ["repos.x.show", "filters.show_bot", "probe.enabled", "repos.bot"]
)
def test_other_keys_are_not_locked(key: str) -> None:
    assert locked_by_no_launch(key) is False
