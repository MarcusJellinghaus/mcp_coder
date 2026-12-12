"""Tests for hub.core.warn_once and its install / remove by the engine."""

from __future__ import annotations

import logging

import pytest

from mcp_coder.hub.core import warn_once
from mcp_coder.hub.core.warn_once import (
    BOT_PATH_LOGGERS,
    SESSION_PATH_LOGGERS,
    WARN_ONCE_LOGGERS,
    WarnOnceFilter,
)
from tests.hub.conftest import EngineFactory

STATUS_LOGGER = "mcp_coder.workflows.vscodeclaude.status"
CYCLE_LOGGER = "mcp_coder.workflows.vscodeclaude.issue_cache"
COORDINATOR_CYCLE_LOGGER = "mcp_coder.workflows.coordinator.cycle"


def _messages(caplog: pytest.LogCaptureFixture) -> list[tuple[int, str]]:
    return [
        (record.levelno, record.getMessage())
        for record in caplog.records
        if record.name == STATUS_LOGGER
    ]


def _installed() -> list[list[WarnOnceFilter]]:
    return [
        [f for f in logging.getLogger(name).filters if isinstance(f, WarnOnceFilter)]
        for name in WARN_ONCE_LOGGERS
    ]


def test_repeated_warning_is_logged_once(caplog: pytest.LogCaptureFixture) -> None:
    log = logging.getLogger(STATUS_LOGGER)
    filt = warn_once.install()
    try:
        with caplog.at_level(logging.DEBUG):
            for _ in range(3):
                log.warning("Issue #%d open but has no status label", 7)
            log.warning("Issue #%d open but has no status label", 8)
            for _ in range(2):
                log.info("info line")
                log.debug("debug line")
    finally:
        warn_once.remove(filt)
    assert _messages(caplog) == [
        (logging.WARNING, "Issue #7 open but has no status label"),
        (logging.WARNING, "Issue #8 open but has no status label"),
        (logging.INFO, "info line"),
        (logging.DEBUG, "debug line"),
        (logging.INFO, "info line"),
        (logging.DEBUG, "debug line"),
    ]


def test_warning_logs_again_after_remove(caplog: pytest.LogCaptureFixture) -> None:
    log = logging.getLogger(STATUS_LOGGER)
    filt = warn_once.install()
    with caplog.at_level(logging.WARNING):
        log.warning("same")
        log.warning("same")
        warn_once.remove(filt)
        log.warning("same")
    assert _messages(caplog) == [(logging.WARNING, "same")] * 2


def test_issue_cache_warning_logs_again_after_recovery(
    caplog: pytest.LogCaptureFixture,
) -> None:
    log = logging.getLogger(CYCLE_LOGGER)
    filt = warn_once.install()
    try:
        with caplog.at_level(logging.INFO):
            log.warning("Failed to build cache for repo: boom")
            log.info("cache built for repo")
            log.warning("Failed to build cache for repo: boom")
    finally:
        warn_once.remove(filt)
    warnings = [
        record.getMessage()
        for record in caplog.records
        if record.name == CYCLE_LOGGER and record.levelno == logging.WARNING
    ]
    assert warnings == ["Failed to build cache for repo: boom"] * 2


def test_default_loggers_are_session_and_bot_paths() -> None:
    assert WARN_ONCE_LOGGERS == SESSION_PATH_LOGGERS + BOT_PATH_LOGGERS
    assert BOT_PATH_LOGGERS == (
        "mcp_coder.workflows.coordinator.cycle",
        "mcp_coder.workflows.pr_health.checks",
    )


def test_install_covers_every_warn_once_logger() -> None:
    filt = warn_once.install()
    try:
        assert all(found == [filt] for found in _installed())
    finally:
        warn_once.remove(filt)
    assert all(not found for found in _installed())


def test_repeated_coordinator_warning_is_logged_once(
    caplog: pytest.LogCaptureFixture,
) -> None:
    log = logging.getLogger(COORDINATOR_CYCLE_LOGGER)
    filt = warn_once.install()
    try:
        with caplog.at_level(logging.WARNING):
            for _ in range(3):
                log.warning("Issue #%d has multiple status labels", 5)
    finally:
        warn_once.remove(filt)
    with caplog.at_level(logging.WARNING):
        log.warning("Issue #%d has multiple status labels", 5)
    warnings = [
        record.getMessage()
        for record in caplog.records
        if record.name == COORDINATOR_CYCLE_LOGGER
    ]
    assert warnings == ["Issue #5 has multiple status labels"] * 2


def test_engine_start_installs_and_stop_removes(
    engine_factory: EngineFactory,
) -> None:
    engine = engine_factory()
    assert all(not found for found in _installed())
    engine.start()
    assert all(len(found) == 1 for found in _installed())
    engine.stop()
    assert all(not found for found in _installed())
