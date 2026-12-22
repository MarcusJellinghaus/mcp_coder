"""Pytest fixtures shared by every subfolder of ``tests/hub/``.

Autouse: hub-log redirect and bot wiring. On request: engine factory,
catalogue, registry, snapshot builder and fake engine.
Plain helpers live in ``tests.hub.builders`` and ``tests.hub.fakes``, session
helpers in ``tests.hub.session_fixtures``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.config.label_config import LabelCatalogue
from mcp_coder.hub.core import log_handlers
from mcp_coder.hub.core.cycles import CYCLES, launch_bot
from mcp_coder.hub.core.model import HubSnapshot
from mcp_coder.hub.core.repos import RepoRegistry
from tests.hub.builders import make_catalogue, make_registry, make_snapshot
from tests.hub.fakes import EngineFactory, FakeEngine


@pytest.fixture(autouse=True)
def _redirect_hub_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Point ``hub.log`` and ``hub-launch.log`` at ``tmp_path``, not the user's."""
    paths = {"hub_log_path": "hub.log", "hub_launch_log_path": "hub-launch.log"}
    for attr, name in paths.items():
        monkeypatch.setattr(log_handlers, attr, lambda p=tmp_path / "logs" / name: p)


@pytest.fixture(name="bot_wiring", autouse=True)
def fixture_bot_wiring(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[Any]]:
    """Swap each registered bot cycle's dispatch and client factory for failing recorders.

    Yields the original ``(dispatch, client_factory)`` pairs, in ``CYCLES`` order.
    """
    calls: list[tuple[Any, ...]] = []

    def record(*args: Any, **_kwargs: Any) -> Any:
        calls.append(args)
        raise AssertionError("real run_dispatch_cycle reached in tests/hub")

    bots = [c for c in CYCLES if isinstance(c, launch_bot.LaunchBotCycle)]
    # pylint: disable-next=protected-access
    originals = [(bot._dispatch, bot._client_factory) for bot in bots]
    for bot in bots:
        monkeypatch.setattr(bot, "_dispatch", record)
        monkeypatch.setattr(bot, "_client_factory", record)
    yield originals
    assert not calls, "real run_dispatch_cycle reached in tests/hub"


@pytest.fixture(name="engine_factory")
def fixture_engine_factory(tmp_path: Path) -> Iterator[EngineFactory]:
    """An ``EngineFactory``; its engines are stopped at teardown."""
    factory = EngineFactory(tmp_path)
    yield factory
    factory.stop_all()


@pytest.fixture(name="catalogue")
def fixture_catalogue() -> LabelCatalogue:
    """The fixture label catalogue."""
    return make_catalogue()


@pytest.fixture(name="registry")
def fixture_registry() -> RepoRegistry:
    """A registry with the one repo ``owner/repo``."""
    return make_registry("repo")


@pytest.fixture(name="snapshot_builder")
def fixture_snapshot_builder() -> Callable[..., HubSnapshot]:
    """The ``make_snapshot`` builder."""
    return make_snapshot


@pytest.fixture(name="fake_engine")
def fixture_fake_engine(tmp_path: Path) -> FakeEngine:
    """A ``FakeEngine`` without scripted snapshots, its store under ``tmp_path``."""
    return FakeEngine(settings_path=tmp_path / "fake_hub.json")
