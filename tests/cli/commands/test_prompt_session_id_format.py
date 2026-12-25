import argparse
import logging
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch

import pytest

from mcp_coder.cli.commands.prompt import execute_prompt


class TestSessionIdOutputFormat:
    """Tests for --output-format session-id functionality."""

    @patch("mcp_coder.cli.commands.prompt.resolve_llm_method")
    @patch("mcp_coder.cli.commands.prompt.prepare_llm_environment")
    @patch("mcp_coder.cli.commands.prompt.prompt_llm")
    def test_session_id_format_returns_only_session_id(
        self,
        mock_prompt_llm: Mock,
        mock_prepare_env: Mock,
        mock_resolve_llm: Mock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """With --output-format session-id, prints only the session_id."""
        mock_resolve_llm.return_value = ("claude", "cli argument")
        mock_prepare_env.return_value = {"MCP_CODER_PROJECT_DIR": "/test"}
        mock_response: dict[str, Any] = {
            "text": "Response text here",
            "session_id": "abc123-session-id",
            "version": "1.0",
            "timestamp": "2024-01-01T00:00:00",
            "provider": "claude",
            "raw_response": {},
        }
        mock_prompt_llm.return_value = mock_response

        args = argparse.Namespace(
            prompt="test prompt",
            output_format="session-id",
            timeout=30,
            llm_method="claude",
            session_id=None,
            continue_session_from=None,
            continue_session=False,
            project_dir=None,
            mcp_config=None,
            settings=None,
        )

        result = execute_prompt(args)

        assert result == 0
        captured = capsys.readouterr()
        assert captured.out.strip() == "abc123-session-id"

    @patch("mcp_coder.cli.commands.prompt.resolve_llm_method")
    @patch("mcp_coder.cli.commands.prompt.prepare_llm_environment")
    @patch("mcp_coder.cli.commands.prompt.prompt_llm")
    def test_session_id_format_error_when_no_session_id(
        self,
        mock_prompt_llm: Mock,
        mock_prepare_env: Mock,
        mock_resolve_llm: Mock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Returns error when response has no session_id."""
        mock_resolve_llm.return_value = ("claude", "cli argument")
        mock_prepare_env.return_value = {"MCP_CODER_PROJECT_DIR": "/test"}
        mock_response: dict[str, Any] = {
            "text": "Response text",
            "session_id": None,  # No session_id
            "version": "1.0",
            "timestamp": "2024-01-01T00:00:00",
            "provider": "claude",
            "raw_response": {},
        }
        mock_prompt_llm.return_value = mock_response

        args = argparse.Namespace(
            prompt="test prompt",
            output_format="session-id",
            timeout=30,
            llm_method="claude",
            session_id=None,
            continue_session_from=None,
            continue_session=False,
            project_dir=None,
            mcp_config=None,
            settings=None,
        )

        with caplog.at_level(logging.DEBUG):
            result = execute_prompt(args)

        assert result == 1  # Error exit code
        assert "No session_id in response" in caplog.text

    @patch("mcp_coder.cli.commands.prompt.resolve_llm_method")
    @patch("mcp_coder.cli.commands.prompt.prepare_llm_environment")
    @patch("mcp_coder.cli.commands.prompt.prompt_llm")
    def test_session_id_format_error_when_empty_session_id(
        self,
        mock_prompt_llm: Mock,
        mock_prepare_env: Mock,
        mock_resolve_llm: Mock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Returns error when response has empty session_id string."""
        mock_resolve_llm.return_value = ("claude", "cli argument")
        mock_prepare_env.return_value = {"MCP_CODER_PROJECT_DIR": "/test"}
        mock_response: dict[str, Any] = {
            "text": "Response text",
            "session_id": "",  # Empty session_id
            "version": "1.0",
            "timestamp": "2024-01-01T00:00:00",
            "provider": "claude",
            "raw_response": {},
        }
        mock_prompt_llm.return_value = mock_response

        args = argparse.Namespace(
            prompt="test prompt",
            output_format="session-id",
            timeout=30,
            llm_method="claude",
            session_id=None,
            continue_session_from=None,
            continue_session=False,
            project_dir=None,
            mcp_config=None,
            settings=None,
        )

        with caplog.at_level(logging.DEBUG):
            result = execute_prompt(args)

        assert result == 1  # Error exit code
        assert "No session_id in response" in caplog.text

    @patch("mcp_coder.cli.commands.prompt.resolve_llm_method")
    @patch("mcp_coder.cli.commands.prompt.prepare_llm_environment")
    @patch("mcp_coder.cli.commands.prompt.prompt_llm")
    def test_session_id_format_with_resume(
        self,
        mock_prompt_llm: Mock,
        mock_prepare_env: Mock,
        mock_resolve_llm: Mock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Session ID format works when resuming existing session."""
        mock_resolve_llm.return_value = ("claude", "cli argument")
        mock_prepare_env.return_value = {"MCP_CODER_PROJECT_DIR": "/test"}
        mock_response: dict[str, Any] = {
            "text": "Continued response",
            "session_id": "existing-session-456",
            "version": "1.0",
            "timestamp": "2024-01-01T00:00:00",
            "provider": "claude",
            "raw_response": {},
        }
        mock_prompt_llm.return_value = mock_response

        args = argparse.Namespace(
            prompt="/discuss",
            output_format="session-id",
            timeout=30,
            llm_method="claude",
            session_id="existing-session-456",
            continue_session_from=None,
            continue_session=False,
            project_dir=None,
            mcp_config=None,
            settings=None,
        )

        result = execute_prompt(args)

        assert result == 0
        captured = capsys.readouterr()
        assert captured.out.strip() == "existing-session-456"
        # Verify session_id was passed to prompt_llm
        call_kwargs = mock_prompt_llm.call_args[1]
        assert call_kwargs["session_id"] == "existing-session-456"


class TestSessionIdStoreResponse:
    """--store-response with --output-format session-id stores the response."""

    @staticmethod
    def _args() -> argparse.Namespace:
        return argparse.Namespace(
            prompt="test prompt",
            output_format="session-id",
            timeout=30,
            llm_method="claude",
            session_id=None,
            continue_session_from=None,
            continue_session=False,
            store_response=True,
            project_dir=None,
            mcp_config=None,
            settings=None,
        )

    @staticmethod
    def _response(session_id: str | None) -> dict[str, Any]:
        return {
            "text": "Response text",
            "session_id": session_id,
            "version": "1.0",
            "timestamp": "2024-01-01T00:00:00",
            "provider": "claude",
            "raw_response": {},
        }

    @patch("mcp_coder.cli.commands.prompt.store_session")
    @patch("mcp_coder.cli.commands.prompt.resolve_llm_method")
    @patch("mcp_coder.cli.commands.prompt.prepare_llm_environment")
    @patch("mcp_coder.cli.commands.prompt.prompt_llm")
    def test_stores_response(
        self,
        mock_prompt_llm: Mock,
        mock_prepare_env: Mock,
        mock_resolve_llm: Mock,
        mock_store: Mock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """The response is stored once, into the project dir."""
        mock_resolve_llm.return_value = ("claude", "cli argument")
        mock_prepare_env.return_value = {"MCP_CODER_PROJECT_DIR": "/test"}
        response = self._response("stored-sess-1")
        mock_prompt_llm.return_value = response
        mock_store.return_value = "/tmp/stored.json"

        result = execute_prompt(self._args())

        assert result == 0
        assert capsys.readouterr().out.strip() == "stored-sess-1"
        mock_store.assert_called_once()
        assert mock_store.call_args[0][0] == response
        assert mock_store.call_args[0][1] == "test prompt"
        assert mock_store.call_args.kwargs["project_dir"] == Path.cwd().resolve()

    @patch("mcp_coder.cli.commands.prompt.store_session")
    @patch("mcp_coder.cli.commands.prompt.resolve_llm_method")
    @patch("mcp_coder.cli.commands.prompt.prepare_llm_environment")
    @patch("mcp_coder.cli.commands.prompt.prompt_llm")
    def test_stores_response_without_session_id(
        self,
        mock_prompt_llm: Mock,
        mock_prepare_env: Mock,
        mock_resolve_llm: Mock,
        mock_store: Mock,
    ) -> None:
        """A response without session id is still stored; exit code stays 1."""
        mock_resolve_llm.return_value = ("claude", "cli argument")
        mock_prepare_env.return_value = {"MCP_CODER_PROJECT_DIR": "/test"}
        mock_prompt_llm.return_value = self._response(None)
        mock_store.return_value = "/tmp/stored.json"

        result = execute_prompt(self._args())

        assert result == 1
        mock_store.assert_called_once()
        assert mock_store.call_args.kwargs["project_dir"] == Path.cwd().resolve()
