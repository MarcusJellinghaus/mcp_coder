"""Tests for hub.core.log_handlers: the rotating ``hub.log`` file handler."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

import pytest

from mcp_coder.hub.core import log_handlers
from mcp_coder.hub.core.app import build_engine
from mcp_coder.hub.core.engine import empty_registry
from mcp_coder.hub.core.log_handlers import build_log_handlers, hub_log_path
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.settings import Settings
from tests.hub.conftest import EngineFactory, SnapshotRecorder

_ORIGINAL_HUB_LOG_PATH = hub_log_path
"""``hub_log_path`` as imported, before the autouse redirect patches the module."""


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
        handler.close()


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
