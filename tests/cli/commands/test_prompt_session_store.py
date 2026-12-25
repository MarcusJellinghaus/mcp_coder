"""Tests for prompt's stored-response lookup in the project folder."""

import argparse
import json
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch

import pytest

from mcp_coder.cli.commands.prompt import execute_prompt
from mcp_coder.llm.storage.session_storage import RESPONSES_SUBDIR

_PROMPT_LLM = "mcp_coder.cli.commands.prompt.prompt_llm"
_RESOLVE_LLM = "mcp_coder.cli.commands.prompt.resolve_llm_method"
_PREPARE_ENV = "mcp_coder.cli.commands.prompt.prepare_llm_environment"
_RESOLVE_MCP = "mcp_coder.cli.commands.prompt.resolve_mcp_config_path"
_RESOLVE_SETTINGS = "mcp_coder.cli.commands.prompt.resolve_claude_settings_path"

_STORED_ID = "stored-claude-session-1234"
_NEW_ID = "new-claude-session-5678"


def _write_stored_response(project_dir: Path, session_id: str) -> None:
    """Write a stored Claude response into the project's responses folder."""
    responses_dir = project_dir / RESPONSES_SUBDIR
    responses_dir.mkdir(parents=True)
    data = {
        "prompt": "earlier",
        "response_data": {"provider": "claude", "session_id": session_id},
    }
    (responses_dir / "response_2025-01-01T10-00-00.json").write_text(
        json.dumps(data), encoding="utf-8"
    )


def _response(session_id: str) -> dict[str, Any]:
    """Minimal LLM response dict returned by the patched prompt_llm."""
    return {
        "text": "Answer",
        "session_id": session_id,
        "version": "1.0",
        "timestamp": "2025-01-01T00:00:00",
        "provider": "claude",
        "raw_response": {},
    }


def _args(project_dir: Path, output_format: str) -> argparse.Namespace:
    """Arguments for a --continue-session prompt in *project_dir*."""
    return argparse.Namespace(
        prompt="follow-up",
        output_format=output_format,
        timeout=30,
        llm_method="claude",
        session_id=None,
        continue_session_from=None,
        continue_session=True,
        store_response=False,
        project_dir=str(project_dir),
        mcp_config=None,
        settings=None,
    )


class TestContinueSessionStdoutClean:
    """--continue-session reports on stderr, so machine formats stay parseable."""

    @patch(_RESOLVE_SETTINGS, return_value=None)
    @patch(_RESOLVE_MCP, return_value=None)
    @patch(_PREPARE_ENV, return_value={})
    @patch(_RESOLVE_LLM, return_value=("claude", "cli argument"))
    @patch(_PROMPT_LLM)
    def test_json_output_parses(
        self,
        mock_prompt_llm: Mock,
        _mock_llm: Mock,
        _mock_env: Mock,
        _mock_mcp: Mock,
        _mock_settings: Mock,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--output-format json prints nothing but the JSON document."""
        _write_stored_response(tmp_path, _STORED_ID)
        mock_prompt_llm.return_value = _response(_NEW_ID)

        result = execute_prompt(_args(tmp_path, "json"))

        assert result == 0
        parsed = json.loads(capsys.readouterr().out)
        assert parsed["session_id"] == _NEW_ID
        assert mock_prompt_llm.call_args[1]["session_id"] == _STORED_ID

    @patch(_RESOLVE_SETTINGS, return_value=None)
    @patch(_RESOLVE_MCP, return_value=None)
    @patch(_PREPARE_ENV, return_value={})
    @patch(_RESOLVE_LLM, return_value=("claude", "cli argument"))
    @patch(_PROMPT_LLM)
    def test_session_id_output_is_only_the_id(
        self,
        mock_prompt_llm: Mock,
        _mock_llm: Mock,
        _mock_env: Mock,
        _mock_mcp: Mock,
        _mock_settings: Mock,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--output-format session-id prints exactly one id line."""
        _write_stored_response(tmp_path, _STORED_ID)
        mock_prompt_llm.return_value = _response(_NEW_ID)

        result = execute_prompt(_args(tmp_path, "session-id"))

        assert result == 0
        assert capsys.readouterr().out == f"{_NEW_ID}\n"
        assert mock_prompt_llm.call_args[1]["session_id"] == _STORED_ID
