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
_STREAM = "mcp_coder.cli.commands.prompt.prompt_llm_stream"
_RESOLVE_LLM = "mcp_coder.cli.commands.prompt.resolve_llm_method"
_PREPARE_ENV = "mcp_coder.cli.commands.prompt.prepare_llm_environment"
_RESOLVE_MCP = "mcp_coder.cli.commands.prompt.resolve_mcp_config_path"
_RESOLVE_SETTINGS = "mcp_coder.cli.commands.prompt.resolve_claude_settings_path"

_STORED_ID = "stored-claude-session-1234"
_NEW_ID = "new-claude-session-5678"


def _write_stored_response(
    project_dir: Path,
    session_id: str,
    provider: str = "claude",
    timestamp: str = "2025-01-01T10-00-00",
) -> Path:
    """Write a stored response into the project's responses folder."""
    responses_dir = project_dir / RESPONSES_SUBDIR
    responses_dir.mkdir(parents=True, exist_ok=True)
    data = {
        "prompt": "earlier",
        "response_data": {"provider": provider, "session_id": session_id},
    }
    file_path = responses_dir / f"response_{timestamp}.json"
    file_path.write_text(json.dumps(data), encoding="utf-8")
    return file_path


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


_PROVIDERS = ["claude", "copilot", "langchain"]


def _stream_events(session_id: str) -> list[dict[str, object]]:
    """Stream events of one answer ending with *session_id*."""
    return [
        {"type": "text_delta", "text": "Answer"},
        {"type": "done", "session_id": session_id},
    ]


def _stream_args(project_dir: Path, **overrides: Any) -> argparse.Namespace:
    """Arguments for a streaming prompt in *project_dir*."""
    values: dict[str, Any] = {
        "prompt": "question",
        "output_format": "text",
        "timeout": 30,
        "llm_method": None,
        "session_id": None,
        "continue_session_from": None,
        "continue_session": False,
        "store_response": False,
        "project_dir": str(project_dir),
        "mcp_config": None,
        "settings": None,
    }
    values.update(overrides)
    return argparse.Namespace(**values)


@pytest.mark.parametrize("provider", _PROVIDERS)
@patch(_RESOLVE_SETTINGS, return_value=None)
@patch(_RESOLVE_MCP, return_value=None)
@patch(_PREPARE_ENV, return_value={})
@patch(_RESOLVE_LLM)
@patch(_STREAM)
def test_store_and_continue_use_project_dir_not_cwd(
    mock_stream: Mock,
    mock_llm: Mock,
    _mock_env: Mock,
    _mock_mcp: Mock,
    _mock_settings: Mock,
    provider: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A response stored for project a resumes in a, not in c, from any shell."""
    project_a, shell_b, project_c = (tmp_path / n for n in ("a", "b", "c"))
    for folder in (project_a, shell_b, project_c):
        folder.mkdir()
    monkeypatch.chdir(shell_b)
    mock_llm.return_value = (provider, "cli argument")
    stored_id = f"{provider}-stored-session"
    mock_stream.side_effect = lambda *_a, **_k: iter(_stream_events(stored_id))

    assert execute_prompt(_stream_args(project_a, store_response=True)) == 0

    assert execute_prompt(_stream_args(project_a, continue_session=True)) == 0
    assert mock_stream.call_args.kwargs["session_id"] == stored_id

    assert execute_prompt(_stream_args(project_c, continue_session=True)) == 0
    assert mock_stream.call_args.kwargs["session_id"] is None

    assert not (shell_b / ".mcp-coder").exists()
    (stored_file,) = (project_a / RESPONSES_SUBDIR).glob("response_*.json")
    stored = json.loads(stored_file.read_text(encoding="utf-8"))
    assert Path(stored["metadata"]["working_directory"]) == project_a.resolve()


@pytest.mark.parametrize("provider", _PROVIDERS)
@patch(_RESOLVE_SETTINGS, return_value=None)
@patch(_RESOLVE_MCP, return_value=None)
@patch(_PREPARE_ENV, return_value={})
@patch(_RESOLVE_LLM)
@patch(_STREAM)
def test_continue_session_picks_own_provider_newest(
    mock_stream: Mock,
    mock_llm: Mock,
    _mock_env: Mock,
    _mock_mcp: Mock,
    _mock_settings: Mock,
    provider: str,
    tmp_path: Path,
) -> None:
    """Among interleaved responses of all providers, the own newest one wins."""
    project_a = tmp_path / "a"
    second = 0
    for round_no in (1, 2):
        for name in _PROVIDERS:
            _write_stored_response(
                project_a,
                f"{name}-{round_no}",
                provider=name,
                timestamp=f"2025-01-01T10-00-{second:02d}",
            )
            second += 1
    mock_llm.return_value = (provider, "cli argument")
    mock_stream.return_value = iter(_stream_events("new-session"))

    assert execute_prompt(_stream_args(project_a, continue_session=True)) == 0

    assert mock_stream.call_args.kwargs["session_id"] == f"{provider}-2"


class TestLangchainContinueSessionFrom:
    """LangChain --continue-session-from takes the id from the named file."""

    @patch(_RESOLVE_SETTINGS, return_value=None)
    @patch(_RESOLVE_MCP, return_value=None)
    @patch(_PREPARE_ENV, return_value={})
    @patch(_RESOLVE_LLM, return_value=("langchain", "cli argument"))
    @patch(_STREAM)
    def test_stored_response_uses_session_id_in_file(
        self,
        mock_stream: Mock,
        _mock_llm: Mock,
        _mock_env: Mock,
        _mock_mcp: Mock,
        _mock_settings: Mock,
        tmp_path: Path,
    ) -> None:
        """A stored response yields its response_data.session_id, not its stem."""
        stored_file = _write_stored_response(
            tmp_path, "lc-stored-id", provider="langchain"
        )
        mock_stream.return_value = iter(_stream_events("new-session"))

        args = _stream_args(tmp_path, continue_session_from=str(stored_file))
        assert execute_prompt(args) == 0

        assert mock_stream.call_args.kwargs["session_id"] == "lc-stored-id"

    @patch(_RESOLVE_SETTINGS, return_value=None)
    @patch(_RESOLVE_MCP, return_value=None)
    @patch(_PREPARE_ENV, return_value={})
    @patch(_RESOLVE_LLM, return_value=("langchain", "cli argument"))
    @patch(_STREAM)
    def test_history_file_uses_file_stem(
        self,
        mock_stream: Mock,
        _mock_llm: Mock,
        _mock_env: Mock,
        _mock_mcp: Mock,
        _mock_settings: Mock,
        tmp_path: Path,
    ) -> None:
        """A LangChain history file (a JSON list) yields its file name stem."""
        history_file = tmp_path / "lc-hist-1.json"
        history_file.write_text(
            json.dumps([{"role": "user", "content": "hi"}]), encoding="utf-8"
        )
        mock_stream.return_value = iter(_stream_events("new-session"))

        args = _stream_args(tmp_path, continue_session_from=str(history_file))
        assert execute_prompt(args) == 0

        assert mock_stream.call_args.kwargs["session_id"] == "lc-hist-1"
