"""Tests for the private helpers extracted from ``execute_icoder``."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mcp_coder.cli.commands.icoder import (
    _build_langchain_permissions,
    _resolve_resume_log_path,
)


def _resume_args(
    continue_session_from: str | None = None, continue_session: bool = False
) -> argparse.Namespace:
    return argparse.Namespace(
        continue_session_from=continue_session_from,
        continue_session=continue_session,
    )


class TestResolveResumeLogPath:
    """``_resolve_resume_log_path`` returns ``(ok, path)``."""

    def test_json_path_rejected(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        response_json = tmp_path / "old_response.json"
        response_json.write_text("{}", encoding="utf-8")

        with caplog.at_level(logging.ERROR):
            result = _resolve_resume_log_path(
                _resume_args(continue_session_from=str(response_json)),
                tmp_path,
                "claude",
            )

        assert result == (False, None)
        assert "now expects a .jsonl" in caplog.text

    def test_missing_jsonl_rejected(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(logging.ERROR):
            result = _resolve_resume_log_path(
                _resume_args(
                    continue_session_from=str(tmp_path / "does_not_exist.jsonl")
                ),
                tmp_path,
                "claude",
            )

        assert result == (False, None)
        assert "Log file not found" in caplog.text

    def test_non_jsonl_suffix_rejected(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        log_txt = tmp_path / "session.txt"
        log_txt.write_text("", encoding="utf-8")

        with caplog.at_level(logging.ERROR):
            result = _resolve_resume_log_path(
                _resume_args(continue_session_from=str(log_txt)),
                tmp_path,
                "claude",
            )

        assert result == (False, None)
        assert "Log file not found" in caplog.text

    def test_valid_jsonl_returned(self, tmp_path: Path) -> None:
        log_path = tmp_path / "icoder_2026-05-01T10-00-00.jsonl"
        log_path.write_text("", encoding="utf-8")

        result = _resolve_resume_log_path(
            _resume_args(continue_session_from=str(log_path)), tmp_path, "claude"
        )

        assert result == (True, log_path)

    def test_continue_session_without_logs(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        (tmp_path / "logs").mkdir()

        with caplog.at_level(logging.INFO):
            result = _resolve_resume_log_path(
                _resume_args(continue_session=True), tmp_path, "claude"
            )

        assert result == (True, None)
        assert "No previous sessions in this project." in caplog.text

    def test_no_resume_flags(self, tmp_path: Path) -> None:
        assert _resolve_resume_log_path(_resume_args(), tmp_path, "claude") == (
            True,
            None,
        )


class TestBuildLangchainPermissions:
    """``_build_langchain_permissions`` only builds objects for langchain + MCP."""

    def test_non_langchain_provider(self) -> None:
        config = MagicMock(degraded=True)

        result = _build_langchain_permissions(config, "/x/.mcp.json", {}, "claude")

        assert result == (None, None, None, False)

    def test_langchain_without_mcp_config(self) -> None:
        config = MagicMock(degraded=True)

        result = _build_langchain_permissions(config, None, {}, "langchain")

        assert result == (None, None, None, False)
