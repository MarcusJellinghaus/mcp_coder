"""Tests for hub.core.log_handlers: the ``hub.log`` file and the log ring buffer."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core import log_handlers
from mcp_coder.hub.core.app import build_engine
from mcp_coder.hub.core.engine import empty_registry
from mcp_coder.hub.core.log_buffer import RingBufferHandler
from mcp_coder.hub.core.log_handlers import (
    build_log_handlers,
    hub_launch_log_path,
    hub_log_path,
)
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.settings import Settings
from tests.hub.conftest import EngineFactory, SnapshotRecorder

_ORIGINAL_HUB_LOG_PATH = hub_log_path
"""``hub_log_path`` as imported, before the autouse redirect patches the module."""

_ORIGINAL_HUB_LAUNCH_LOG_PATH = hub_launch_log_path
"""``hub_launch_log_path`` as imported, before the autouse redirect."""


def test_build_engine_has_rotating_hub_file_handler(tmp_path: Path) -> None:
    engine = build_engine(
        HubOptions(),
        SnapshotRecorder(),
        settings_path=tmp_path / "hub.json",
        registry_provider=empty_registry,
    )
    handler = engine.log_handlers["hub_file"]
    try:
        assert isinstance(handler, RotatingFileHandler)
        assert handler.maxBytes == 5 * 1024 * 1024
        assert handler.backupCount == 3
        assert handler.encoding == "utf-8"
        assert Path(handler.baseFilename) == tmp_path / "logs" / "hub.log"
    finally:
        for built in engine.log_handlers.values():
            built.close()


def test_build_engine_has_log_buffer_after_hub_file(tmp_path: Path) -> None:
    engine = build_engine(
        HubOptions(),
        SnapshotRecorder(),
        settings_path=tmp_path / "hub.json",
        registry_provider=empty_registry,
    )
    try:
        assert list(engine.log_handlers) == ["hub_file", "log_buffer", "launch_file"]
        assert isinstance(engine.log_handlers["log_buffer"], RingBufferHandler)
    finally:
        for handler in engine.log_handlers.values():
            handler.close()


def test_build_engine_has_rotating_launch_file_handler(tmp_path: Path) -> None:
    engine = build_engine(
        HubOptions(),
        SnapshotRecorder(),
        settings_path=tmp_path / "hub.json",
        registry_provider=empty_registry,
    )
    handler = engine.log_handlers["launch_file"]
    try:
        assert isinstance(handler, RotatingFileHandler)
        assert handler.maxBytes == 1024 * 1024
        assert handler.backupCount == 3
        assert handler.encoding == "utf-8"
        assert Path(handler.baseFilename) == tmp_path / "logs" / "hub-launch.log"
    finally:
        for built in engine.log_handlers.values():
            built.close()


def test_launch_loggers() -> None:
    loggers = log_handlers.LAUNCH_LOGGERS
    assert loggers == {"mcp_coder.hub.bot", "mcp_coder.hub.launch"}


@pytest.mark.parametrize(
    "data",
    [
        pytest.param({}, id="default"),
        pytest.param({"log": {"level": "DEBUG"}}, id="debug"),
        pytest.param({"log": {"level": "WARNING"}}, id="warning"),
    ],
)
def test_launch_file_level_is_always_info(data: dict[str, Any]) -> None:
    handler = log_handlers.LAUNCH_FILE.factory(Settings(data))
    try:
        assert handler.level == logging.INFO
    finally:
        handler.close()


def test_launch_file_writes_launch_records_only(tmp_path: Path) -> None:
    handler = log_handlers.LAUNCH_FILE.factory(Settings({}))
    names = [
        "mcp_coder.hub.bot",
        "mcp_coder.hub.launch",
        "mcp_coder.hub.bot.child",
        "mcp_coder.hub.botany",
        "mcp_coder.hub.core.engine",
        "mcp_coder.workflows.coordinator",
    ]
    try:
        for name in names:
            handler.handle(
                logging.LogRecord(
                    name, logging.INFO, __file__, 1, f"from {name}", None, None
                )
            )
    finally:
        handler.close()
    text = (tmp_path / "logs" / "hub-launch.log").read_text(encoding="utf-8")
    assert "INFO mcp_coder.hub.bot: from mcp_coder.hub.bot" in text
    assert "INFO mcp_coder.hub.launch: from mcp_coder.hub.launch" in text
    assert "from mcp_coder.hub.bot.child" in text
    assert "from mcp_coder.hub.botany" not in text
    assert "from mcp_coder.hub.core.engine" not in text
    assert "from mcp_coder.workflows.coordinator" not in text


_FACTORIES = [
    pytest.param(log_handlers.HUB_FILE, id="hub_file"),
    pytest.param(log_handlers.LOG_BUFFER, id="log_buffer"),
]


@pytest.mark.parametrize("spec", _FACTORIES)
@pytest.mark.parametrize(
    ("data", "expected"),
    [
        pytest.param({}, logging.INFO, id="default"),
        pytest.param({"log": {"level": "WARNING"}}, logging.WARNING, id="warning"),
        pytest.param({"log": {"level": "DEBUG"}}, logging.DEBUG, id="debug"),
        pytest.param({"log": {"level": "OUTPUT"}}, logging.INFO, id="output"),
        pytest.param({"log": {"level": "bogus"}}, logging.INFO, id="bogus"),
        pytest.param({"log": {"level": 5}}, logging.INFO, id="int"),
    ],
)
def test_factory_start_level(
    spec: log_handlers.LogHandlerSpec, data: dict[str, Any], expected: int
) -> None:
    handler = spec.factory(Settings(data))
    try:
        assert handler.level == expected
    finally:
        handler.close()


@pytest.mark.parametrize("spec", _FACTORIES)
def test_factory_leaves_root_level_and_does_not_warn(
    spec: log_handlers.LogHandlerSpec, caplog: pytest.LogCaptureFixture
) -> None:
    root = logging.getLogger()
    before = root.level
    handler = spec.factory(Settings({"log": {"level": "bogus"}}))
    try:
        assert root.level == before
        assert not [r for r in caplog.records if r.levelno >= logging.WARNING]
    finally:
        handler.close()


def test_info_record_in_log_buffer_while_running_and_detached_after_stop(
    engine_factory: EngineFactory,
) -> None:
    root = logging.getLogger()
    saved = root.level
    try:
        engine = engine_factory(
            log_handlers=build_log_handlers(log_handlers.LOG_HANDLERS, Settings({}))
        )
        buffer = engine.log_handlers["log_buffer"]
        assert isinstance(buffer, RingBufferHandler)
        engine.start()
        try:
            logging.getLogger("mcp_coder.hub.test_probe").info("buffer probe")
            messages = [
                (line.level, line.logger, line.message)
                for line in buffer.snapshot_since(0)
            ]
            assert (
                logging.INFO,
                "mcp_coder.hub.test_probe",
                "buffer probe",
            ) in messages
        finally:
            engine.stop()
        assert buffer not in root.handlers
    finally:
        root.setLevel(saved)


def test_info_record_written_while_running_and_root_level_restored(
    engine_factory: EngineFactory, tmp_path: Path
) -> None:
    root = logging.getLogger()
    saved = root.level
    root.setLevel(logging.WARNING)
    try:
        engine = engine_factory(
            log_handlers=build_log_handlers(log_handlers.LOG_HANDLERS, Settings({}))
        )
        engine.start()
        try:
            logging.getLogger("mcp_coder.hub.test_probe").info("hub log ä")
        finally:
            engine.stop()
        assert root.level == logging.WARNING
    finally:
        root.setLevel(saved)
    text = (tmp_path / "logs" / "hub.log").read_text(encoding="utf-8")
    assert "INFO mcp_coder.hub.test_probe: hub log ä" in text


def test_rollover_creates_backup(tmp_path: Path) -> None:
    handler = log_handlers.HUB_FILE.factory(Settings({}))
    assert isinstance(handler, RotatingFileHandler)
    try:
        handler.emit(
            logging.LogRecord("probe", logging.INFO, __file__, 1, "line", None, None)
        )
        handler.doRollover()
    finally:
        handler.close()
    assert (tmp_path / "logs" / "hub.log.1").exists()


def test_hub_log_path_under_user_app_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    names: list[str] = []

    def fake_app_data(name: str) -> Path:
        names.append(name)
        return tmp_path / "appdata"

    monkeypatch.setattr(log_handlers, "get_user_app_data_dir", fake_app_data)
    path = _ORIGINAL_HUB_LOG_PATH()
    assert path == tmp_path / "appdata" / "logs" / "hub.log"
    assert names == ["mcp_coder"]
    assert not path.parent.exists()


def test_hub_launch_log_path_under_user_app_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        log_handlers, "get_user_app_data_dir", lambda _name: tmp_path / "appdata"
    )
    path = _ORIGINAL_HUB_LAUNCH_LOG_PATH()
    assert path == tmp_path / "appdata" / "logs" / "hub-launch.log"
    assert not path.parent.exists()
