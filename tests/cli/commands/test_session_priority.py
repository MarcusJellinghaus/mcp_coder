"""Test session continuation parameter priority."""

import argparse
import json
import logging
from pathlib import Path
from unittest.mock import Mock, mock_open, patch

import pytest

from mcp_coder.cli.commands.prompt import _resolve_resume_session_id, execute_prompt

# Common patches needed for all tests
_STREAM = "mcp_coder.cli.commands.prompt.prompt_llm_stream"
_RESOLVE_LLM = "mcp_coder.cli.commands.prompt.resolve_llm_method"
_PREPARE_ENV = "mcp_coder.cli.commands.prompt.prepare_llm_environment"
_RESOLVE_MCP = "mcp_coder.cli.commands.prompt.resolve_mcp_config_path"


def _stream_events(session_id: str = "test-session") -> list[dict[str, object]]:
    """Create minimal stream events for testing."""
    return [
        {"type": "text_delta", "text": "Response"},
        {"type": "done", "usage": {}, "session_id": session_id},
    ]


class TestSessionPriority:
    """Test priority order: --session-id > --continue-session-from > --continue-session."""

    @patch(_RESOLVE_MCP, return_value=None)
    @patch(_PREPARE_ENV, return_value={"MCP_CODER_PROJECT_DIR": "/test"})
    @patch(_RESOLVE_LLM, return_value=("claude", "cli"))
    @patch(_STREAM)
    def test_session_id_alone(
        self,
        mock_prompt_llm_stream: Mock,
        mock_llm: Mock,
        mock_env: Mock,
        mock_mcp: Mock,
    ) -> None:
        """Test --session-id is used when provided alone."""
        mock_prompt_llm_stream.return_value = iter(_stream_events("explicit-123"))

        args = argparse.Namespace(
            prompt="Test",
            session_id="explicit-123",
            continue_session_from=None,
            continue_session=False,
            llm_method="claude",
            mcp_config=None,
            settings=None,
            project_dir=None,
        )

        execute_prompt(args)

        mock_prompt_llm_stream.assert_called_once()
        assert mock_prompt_llm_stream.call_args[1]["session_id"] == "explicit-123"

    @patch(_RESOLVE_MCP, return_value=None)
    @patch(_PREPARE_ENV, return_value={"MCP_CODER_PROJECT_DIR": "/test"})
    @patch(_RESOLVE_LLM, return_value=("claude", "cli"))
    @patch(_STREAM)
    @patch(
        "builtins.open",
        mock_open(read_data=json.dumps({"response_data": {"session_id": "file-456"}})),
    )
    @patch("os.path.exists", return_value=True)
    def test_session_id_overrides_continue_session_from(
        self,
        mock_exists: Mock,
        mock_prompt_llm_stream: Mock,
        mock_llm: Mock,
        mock_env: Mock,
        mock_mcp: Mock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test --session-id takes priority over --continue-session-from."""
        mock_prompt_llm_stream.return_value = iter(_stream_events("explicit-123"))

        args = argparse.Namespace(
            prompt="Test",
            session_id="explicit-123",
            continue_session_from="file.json",
            continue_session=False,
            llm_method="claude",
            mcp_config=None,
            settings=None,
            project_dir=None,
        )

        with caplog.at_level(logging.DEBUG):
            execute_prompt(args)

        mock_prompt_llm_stream.assert_called_once()
        assert mock_prompt_llm_stream.call_args[1]["session_id"] == "explicit-123"

        assert "Using explicit session ID" in caplog.text

    @patch(_RESOLVE_MCP, return_value=None)
    @patch(_PREPARE_ENV, return_value={"MCP_CODER_PROJECT_DIR": "/test"})
    @patch(_RESOLVE_LLM, return_value=("claude", "cli"))
    @patch(_STREAM)
    @patch("mcp_coder.llm.storage.find_latest_session")
    @patch(
        "builtins.open",
        mock_open(read_data=json.dumps({"response_data": {"session_id": "file-789"}})),
    )
    @patch("os.path.exists", return_value=True)
    def test_session_id_overrides_continue_session(
        self,
        mock_exists: Mock,
        mock_find: Mock,
        mock_prompt_llm_stream: Mock,
        mock_llm: Mock,
        mock_env: Mock,
        mock_mcp: Mock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test --session-id takes priority over --continue-session."""
        mock_prompt_llm_stream.return_value = iter(_stream_events("explicit-123"))
        mock_find.return_value = "latest.json"

        args = argparse.Namespace(
            prompt="Test",
            session_id="explicit-123",
            continue_session_from=None,
            continue_session=True,
            llm_method="claude",
            mcp_config=None,
            settings=None,
            project_dir=None,
        )

        with caplog.at_level(logging.DEBUG):
            execute_prompt(args)

        mock_prompt_llm_stream.assert_called_once()
        assert mock_prompt_llm_stream.call_args[1]["session_id"] == "explicit-123"

        assert "Using explicit session ID" in caplog.text

    @patch(_RESOLVE_MCP, return_value=None)
    @patch(_PREPARE_ENV, return_value={"MCP_CODER_PROJECT_DIR": "/test"})
    @patch(_RESOLVE_LLM, return_value=("claude", "cli"))
    @patch(_STREAM)
    @patch(
        "builtins.open",
        mock_open(read_data=json.dumps({"response_data": {"session_id": "file-456"}})),
    )
    @patch("os.path.exists", return_value=True)
    def test_continue_session_from_when_no_session_id(
        self,
        mock_exists: Mock,
        mock_prompt_llm_stream: Mock,
        mock_llm: Mock,
        mock_env: Mock,
        mock_mcp: Mock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test --continue-session-from works when --session-id not provided."""
        mock_prompt_llm_stream.return_value = iter(_stream_events("file-456"))

        args = argparse.Namespace(
            prompt="Test",
            session_id=None,
            continue_session_from="file.json",
            continue_session=False,
            llm_method="claude",
            mcp_config=None,
            settings=None,
            project_dir=None,
        )

        with caplog.at_level(logging.DEBUG):
            execute_prompt(args)

        mock_prompt_llm_stream.assert_called_once()
        assert mock_prompt_llm_stream.call_args[1]["session_id"] == "file-456"

        assert "Resuming session" in caplog.text

    @patch(_RESOLVE_MCP, return_value=None)
    @patch(_PREPARE_ENV, return_value={"MCP_CODER_PROJECT_DIR": "/test"})
    @patch(_RESOLVE_LLM, return_value=("claude", "cli"))
    @patch(_STREAM)
    @patch("mcp_coder.cli.commands.prompt.find_latest_session")
    @patch(
        "builtins.open",
        mock_open(read_data=json.dumps({"response_data": {"session_id": "file-789"}})),
    )
    @patch("os.path.exists", return_value=True)
    def test_continue_session_when_no_session_id(
        self,
        mock_exists: Mock,
        mock_find: Mock,
        mock_prompt_llm_stream: Mock,
        mock_llm: Mock,
        mock_env: Mock,
        mock_mcp: Mock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test --continue-session works when --session-id not provided."""
        mock_prompt_llm_stream.return_value = iter(_stream_events("file-789"))
        mock_find.return_value = (
            ".mcp-coder/responses/response_2025-09-19T14-30-22.json"
        )

        args = argparse.Namespace(
            prompt="Test",
            session_id=None,
            continue_session_from=None,
            continue_session=True,
            llm_method="claude",
            mcp_config=None,
            settings=None,
            project_dir=None,
        )

        with caplog.at_level(logging.DEBUG):
            execute_prompt(args)

        mock_prompt_llm_stream.assert_called_once()
        assert mock_prompt_llm_stream.call_args[1]["session_id"] == "file-789"

        assert "Resuming session" in caplog.text

    @patch(_RESOLVE_MCP, return_value=None)
    @patch(_PREPARE_ENV, return_value={"MCP_CODER_PROJECT_DIR": "/test"})
    @patch(_RESOLVE_LLM, return_value=("claude", "cli"))
    @patch(_STREAM)
    @patch("mcp_coder.cli.commands.prompt.find_latest_session", return_value=None)
    def test_continue_session_no_sessions_message_includes_store_response_hint(
        self,
        mock_find: Mock,
        mock_prompt_llm_stream: Mock,
        mock_llm: Mock,
        mock_env: Mock,
        mock_mcp: Mock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Verify the message includes --store-response guidance."""
        mock_prompt_llm_stream.return_value = iter(_stream_events())

        args = argparse.Namespace(
            prompt="test",
            session_id=None,
            continue_session_from=None,
            continue_session=True,
            llm_method="claude",
            mcp_config=None,
            settings=None,
            project_dir=None,
        )

        with caplog.at_level(logging.DEBUG):
            result = execute_prompt(args)

        assert result == 0
        assert "Save conversations with --store-response" in caplog.text


_FIND = "mcp_coder.cli.commands.prompt.find_latest_session"
_EXTRACT = "mcp_coder.cli.commands.prompt.extract_session_id"
_EXTRACT_LC = "mcp_coder.cli.commands.prompt.extract_langchain_session_id"
_PROJECT_DIR = Path("/project")


def _ns(
    session_id: str | None = None,
    continue_session_from: str | None = None,
    continue_session: bool = False,
) -> argparse.Namespace:
    """Namespace with only the session-continuation attributes."""
    return argparse.Namespace(
        session_id=session_id,
        continue_session_from=continue_session_from,
        continue_session=continue_session,
    )


class TestResolveResumeSessionId:
    """Direct tests of the session-continuation resolution helper."""

    @patch(_EXTRACT)
    @patch(_FIND)
    def test_explicit_session_id_wins(
        self, mock_find: Mock, mock_extract: Mock, caplog: pytest.LogCaptureFixture
    ) -> None:
        """--session-id beats both file-based options and says so."""
        with caplog.at_level(logging.DEBUG):
            result = _resolve_resume_session_id(
                _ns("explicit-1", "file.json", True), "claude", _PROJECT_DIR
            )
        assert result == "explicit-1"
        assert "Using explicit session ID" in caplog.text
        mock_find.assert_not_called()
        mock_extract.assert_not_called()

    @patch(_EXTRACT)
    def test_explicit_session_id_alone_is_silent(
        self, mock_extract: Mock, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Without file-based options the explicit-ID line is not logged."""
        with caplog.at_level(logging.DEBUG):
            result = _resolve_resume_session_id(
                _ns("explicit-1"), "claude", _PROJECT_DIR
            )
        assert result == "explicit-1"
        assert "Using explicit session ID" not in caplog.text

    @patch(_EXTRACT, return_value="from-file-123456789")
    @patch(_FIND)
    def test_continue_session_from_beats_continue_session(
        self, mock_find: Mock, mock_extract: Mock, caplog: pytest.LogCaptureFixture
    ) -> None:
        """--continue-session-from is used ahead of --continue-session."""
        with caplog.at_level(logging.DEBUG):
            result = _resolve_resume_session_id(
                _ns(None, "file.json", True), "claude", _PROJECT_DIR
            )
        assert result == "from-file-123456789"
        mock_find.assert_not_called()
        mock_extract.assert_called_once_with("file.json")
        assert "Resuming session: from-file-123456..." in caplog.text

    @patch(_EXTRACT, return_value="latest-id")
    @patch(_FIND, return_value="latest.json")
    def test_continue_session_uses_latest_file(
        self, mock_find: Mock, mock_extract: Mock
    ) -> None:
        """--continue-session looks up the latest file of project and provider."""
        result = _resolve_resume_session_id(
            _ns(None, None, True), "claude", _PROJECT_DIR
        )
        assert result == "latest-id"
        mock_find.assert_called_once_with(_PROJECT_DIR, "claude")
        mock_extract.assert_called_once_with("latest.json")

    @pytest.mark.parametrize(
        ("continue_from", "continue_session", "expected_file"),
        [("file.json", False, "file.json"), (None, True, "latest.json")],
    )
    @patch(_FIND, return_value="latest.json")
    @patch(_EXTRACT_LC, return_value="lc-session")
    @patch(_EXTRACT)
    def test_langchain_uses_langchain_extraction(
        self,
        mock_extract: Mock,
        mock_extract_lc: Mock,
        mock_find: Mock,
        continue_from: str | None,
        continue_session: bool,
        expected_file: str,
    ) -> None:
        """The langchain provider reads the session ID with its own extractor."""
        result = _resolve_resume_session_id(
            _ns(None, continue_from, continue_session), "langchain", _PROJECT_DIR
        )
        assert result == "lc-session"
        mock_extract_lc.assert_called_once_with(expected_file)
        mock_extract.assert_not_called()
        if continue_session:
            mock_find.assert_called_once_with(_PROJECT_DIR, "langchain")
        else:
            mock_find.assert_not_called()

    @patch(_EXTRACT_LC)
    @patch(_EXTRACT, return_value=None)
    def test_claude_missing_session_id_warns(
        self,
        mock_extract: Mock,
        mock_extract_lc: Mock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """A file without a session ID starts a new conversation with a warning."""
        with caplog.at_level(logging.DEBUG):
            result = _resolve_resume_session_id(
                _ns(None, "file.json"), "claude", _PROJECT_DIR
            )
        assert result is None
        mock_extract_lc.assert_not_called()
        assert "No session_id found in stored response" in caplog.text

    @patch(_EXTRACT)
    @patch(_FIND, return_value=None)
    def test_no_files_line(
        self, mock_find: Mock, mock_extract: Mock, caplog: pytest.LogCaptureFixture
    ) -> None:
        """--continue-session without stored files logs the no-files line."""
        with caplog.at_level(logging.DEBUG):
            result = _resolve_resume_session_id(
                _ns(None, None, True), "claude", _PROJECT_DIR
            )
        assert result is None
        mock_extract.assert_not_called()
        assert "No previous response files found" in caplog.text
        assert "Save conversations with --store-response" in caplog.text

    def test_no_options_returns_none(self) -> None:
        """No continuation option means a new conversation."""
        assert (
            _resolve_resume_session_id(argparse.Namespace(), "claude", _PROJECT_DIR)
            is None
        )
