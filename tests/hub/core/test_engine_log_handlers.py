"""Tests for hub.core.engine: log handlers attached while the engine runs."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.log_buffer import set_log_level
from mcp_coder.hub.core.log_handlers import (
    LOG_HANDLERS,
    LogHandlerSpec,
    build_log_handlers,
)
from mcp_coder.hub.core.settings import Settings
from tests.hub.conftest import EngineFactory

NOTICE_LOGGER = "mcp_coder.hub.launch"


class _Collect(logging.Handler):
    """Keeps every record it handles."""

    def __init__(self) -> None:
        super().__init__(logging.NOTSET)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


def _settings_warnings(handler: _Collect) -> list[logging.LogRecord]:
    return [
        r
        for r in handler.records
        if r.name == NOTICE_LOGGER
        and r.levelno >= logging.WARNING
        and r.getMessage().startswith("Hub settings")
    ]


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


def test_settings_load_problem_reaches_hub_handlers_after_start(
    engine_factory: EngineFactory, tmp_path: Path
) -> None:
    (tmp_path / "hub0.json").write_bytes(b"\x00" * 16)
    handler = _Collect()
    engine = engine_factory(log_handlers={"capture": handler})
    assert not handler.records
    engine.start()
    try:
        found = _settings_warnings(handler)
    finally:
        engine.stop()
    assert len(found) == 1
    assert found[0].levelno == logging.WARNING
    assert "defaults loaded" in found[0].getMessage()


@pytest.mark.parametrize("valid", [True, False])
def test_no_settings_notice_without_load_problem(
    engine_factory: EngineFactory, valid: bool
) -> None:
    handler = _Collect()
    settings: dict[str, object] | None = {} if valid else None
    engine = engine_factory(settings=settings, log_handlers={"capture": handler})
    engine.start()
    try:
        found = _settings_warnings(handler)
    finally:
        engine.stop()
    assert not found


def test_settings_load_problem_reaches_launch_log(
    engine_factory: EngineFactory, tmp_path: Path
) -> None:
    (tmp_path / "hub0.json").write_bytes(b"\x00" * 16)
    root = logging.getLogger()
    saved = root.level
    settings = Settings({"log": {"level": "INFO"}})
    try:
        engine = engine_factory(log_handlers=build_log_handlers(LOG_HANDLERS, settings))
        engine.start()
        engine.stop()
    finally:
        root.setLevel(saved)
    launch = (tmp_path / "logs" / "hub-launch.log").read_text(encoding="utf-8")
    hub_log = (tmp_path / "logs" / "hub.log").read_text(encoding="utf-8")
    assert launch.count("Hub settings were unreadable") == 1
    assert hub_log.count("Hub settings were unreadable") == 1


def test_bot_info_reaches_launch_log_at_warning_level(
    engine_factory: EngineFactory, tmp_path: Path
) -> None:
    root = logging.getLogger()
    saved = root.level
    settings = Settings({"log": {"level": "WARNING"}})
    try:
        engine = engine_factory(log_handlers=build_log_handlers(LOG_HANDLERS, settings))
        engine.start()
        try:
            set_log_level(engine.log_handlers, logging.WARNING)
            logging.getLogger("mcp_coder.hub.bot").info("bot probe")
            logging.getLogger("mcp_coder.hub.test_probe").info("hub probe")
        finally:
            engine.stop()
    finally:
        root.setLevel(saved)
    launch = (tmp_path / "logs" / "hub-launch.log").read_text(encoding="utf-8")
    assert "INFO mcp_coder.hub.bot: bot probe" in launch
    assert "hub probe" not in launch
    hub_log = tmp_path / "logs" / "hub.log"
    assert not hub_log.exists() or "probe" not in hub_log.read_text(encoding="utf-8")
