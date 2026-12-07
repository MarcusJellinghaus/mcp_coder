"""Tests for hub.core.engine: log handlers attached while the engine runs."""

from __future__ import annotations

import logging

import pytest

from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.log_handlers import LogHandlerSpec, build_log_handlers
from mcp_coder.hub.core.settings import Settings
from tests.hub.conftest import EngineFactory


def _specs() -> list[LogHandlerSpec]:
    """Two specs registered out of ``order``."""
    return [
        LogHandlerSpec("ring", 20, lambda _s: logging.NullHandler()),
        LogHandlerSpec("file", 10, lambda _s: logging.NullHandler()),
    ]


def _engine(factory: EngineFactory) -> HubEngine:
    return factory(log_handlers=build_log_handlers(_specs(), Settings({})))


def test_handlers_attached_in_order_and_detached_on_stop(
    engine_factory: EngineFactory,
) -> None:
    engine = _engine(engine_factory)
    root = logging.getLogger()
    file_handler = engine.log_handlers["file"]
    ring_handler = engine.log_handlers["ring"]
    assert list(engine.log_handlers) == ["file", "ring"]
    assert file_handler not in root.handlers
    engine.start()
    try:
        assert root.handlers.index(file_handler) < root.handlers.index(ring_handler)
    finally:
        engine.stop()
    assert file_handler not in root.handlers
    assert ring_handler not in root.handlers


def test_stop_tolerates_closed_and_removed_handlers(
    engine_factory: EngineFactory,
) -> None:
    engine = _engine(engine_factory)
    root = logging.getLogger()
    engine.start()
    engine.log_handlers["file"].close()
    root.removeHandler(engine.log_handlers["ring"])
    engine.stop()
    assert engine.log_handlers["file"] not in root.handlers
    assert engine.log_handlers["ring"] not in root.handlers


@pytest.mark.parametrize(
    ("before", "running"),
    [(logging.WARNING, logging.INFO), (logging.DEBUG, logging.DEBUG)],
)
def test_root_level_lowered_to_info_while_running_and_restored(
    engine_factory: EngineFactory, before: int, running: int
) -> None:
    root = logging.getLogger()
    saved = root.level
    root.setLevel(before)
    try:
        engine = _engine(engine_factory)
        engine.start()
        try:
            assert root.level == running
        finally:
            engine.stop()
        assert root.level == before
    finally:
        root.setLevel(saved)
