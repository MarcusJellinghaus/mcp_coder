"""Tests for log_utils shim — log suppression, dual sinks and the file fallback."""

import json
import logging
from datetime import datetime
from pathlib import Path

import pytest

from mcp_coder.utils.log_utils import OUTPUT, setup_logging

_MARKER = "_mcp_coder_utils_handler"


def _marked_handlers() -> list[logging.Handler]:
    """Return the root handlers that mcp-coder-utils' setup_logging added."""
    return [h for h in logging.getLogger().handlers if getattr(h, _MARKER, False)]


class TestDualSinks:
    """setup_logging() writes a JSON file and the console at independent levels."""

    def test_file_and_console_at_independent_levels(self, tmp_path: Path) -> None:
        """The file gets INFO records with a UTC timestamp; the console stays at OUTPUT."""
        log_file = tmp_path / "x.jsonl"
        setup_logging("INFO", str(log_file), console_level="OUTPUT")

        logging.getLogger("mcp_coder.test_shim").info("dual sink message")
        for handler in _marked_handlers():
            handler.flush()

        lines = log_file.read_text(encoding="utf-8").splitlines()
        assert len(lines) == 1
        record = json.loads(lines[0])
        assert record["message"] == "dual sink message"
        stamp = datetime.fromisoformat(record["timestamp"])
        assert stamp.tzinfo is not None

        consoles = [
            h for h in _marked_handlers() if not isinstance(h, logging.FileHandler)
        ]
        assert len(consoles) == 1
        assert consoles[0].level == OUTPUT

    def test_failing_file_open_falls_back_to_console(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A log file that cannot be created leaves console-only logging and a notice."""
        blocker = tmp_path / "f"
        blocker.write_text("not a directory", encoding="utf-8")
        log_file = blocker / "x.jsonl"

        with caplog.at_level(OUTPUT):
            setup_logging("INFO", str(log_file), console_level="OUTPUT")

        handlers = _marked_handlers()
        assert not [h for h in handlers if isinstance(h, logging.FileHandler)]
        assert len(handlers) == 1
        assert handlers[0].level == OUTPUT
        notices = [
            r
            for r in caplog.records
            if r.levelno == OUTPUT and "Detailed log file not written" in r.getMessage()
        ]
        assert len(notices) == 1


class TestLogSuppressionShim:
    """Verify setup_logging() suppresses noisy third-party loggers."""

    def test_github_suppressed_after_setup(self) -> None:
        """github.Requester should be at INFO after setup_logging()."""
        setup_logging("DEBUG")
        assert logging.getLogger("github.Requester").level == logging.INFO

    def test_openai_base_client_suppressed_after_setup(self) -> None:
        """openai._base_client should be at INFO after setup_logging()."""
        setup_logging("DEBUG")
        assert logging.getLogger("openai._base_client").level == logging.INFO

    def test_urllib3_suppressed_after_setup(self) -> None:
        """urllib3.connectionpool should be at INFO after setup_logging()."""
        setup_logging("DEBUG")
        assert logging.getLogger("urllib3.connectionpool").level == logging.INFO

    def test_httpcore_suppressed_after_setup(self) -> None:
        """httpcore should be at WARNING after setup_logging()."""
        setup_logging("DEBUG")
        assert logging.getLogger("httpcore").level == logging.WARNING

    def test_httpx_suppressed_after_setup(self) -> None:
        """httpx should be at WARNING after setup_logging()."""
        setup_logging("DEBUG")
        assert logging.getLogger("httpx").level == logging.WARNING

    def test_github_retry_suppressed_after_setup(self) -> None:
        """github.GithubRetry should be at WARNING after setup_logging()."""
        setup_logging("DEBUG")
        assert logging.getLogger("github.GithubRetry").level == logging.WARNING
