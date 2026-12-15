"""Tests that verify uses the shared resolve_llm_method()."""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.cli.commands.verify.probes import VerifyProbes

from .conftest import fake_probes, run_verify


def _minimal_llm_response() -> dict[str, Any]:
    """Return a minimal LLMResponseDict-shaped dict for faking prompt_llm."""
    return {
        "version": "1.0",
        "timestamp": "2026-01-01T00:00:00",
        "text": "OK",
        "session_id": None,
        "provider": "claude",
        "raw_response": {},
    }


def _claude_ok() -> dict[str, Any]:
    return {
        "cli_found": {"ok": True, "value": "YES"},
        "cli_works": {"ok": True, "value": "YES"},
        "api_integration": {"ok": True, "value": "OK", "error": None},
        "overall_ok": True,
    }


def _langchain_ok() -> dict[str, Any]:
    return {
        "backend": {"ok": True, "value": "openai"},
        "model": {"ok": True, "value": "gpt-4"},
        "api_key": {"ok": True, "value": "sk-ab...7x2f", "source": "env var"},
        "langchain_core": {"ok": True, "value": "installed"},
        "backend_package": {"ok": True, "value": "langchain-openai installed"},
        "overall_ok": True,
    }


def _mlflow_not_installed() -> dict[str, Any]:
    return {
        "installed": {"ok": False, "value": "not installed"},
        "overall_ok": True,
    }


def _probes(resolve: MagicMock) -> VerifyProbes:
    """Fake probes whose provider comes from *resolve*; no ``.mcp.json``."""
    return fake_probes(
        verify_config=MagicMock(
            return_value={
                "entries": [{"label": "Config file", "status": "ok", "value": "ok"}],
                "has_error": False,
            }
        ),
        resolve_llm_method=resolve,
        resolve_mcp_config_path=MagicMock(return_value=None),
        verify_claude=MagicMock(return_value=_claude_ok()),
        verify_langchain=MagicMock(return_value=_langchain_ok()),
        verify_mlflow=MagicMock(return_value=_mlflow_not_installed()),
        prompt_llm=MagicMock(return_value=_minimal_llm_response()),
    )


class TestVerifyUsesSharedResolveLlmMethod:
    """Tests that verify uses the shared resolve_llm_method()."""

    def test_verify_uses_llm_method_arg(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """--llm-method langchain is passed to resolve_llm_method and used."""
        resolve = MagicMock(return_value=("langchain", "cli argument"))

        result = run_verify(
            _probes(resolve), llm_method="langchain", project_dir=str(tmp_path)
        )

        resolve.assert_called_once_with("langchain")
        assert result == 0
        output = capsys.readouterr().out
        assert "langchain" in output
        assert "cli argument" in output

    def test_verify_defaults_to_config(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """No --llm-method: resolve_llm_method returns config default_provider."""
        resolve = MagicMock(return_value=("langchain", "config default_provider"))

        result = run_verify(_probes(resolve), project_dir=str(tmp_path))

        resolve.assert_called_once_with(None)
        assert result == 0
        output = capsys.readouterr().out
        assert "langchain" in output
        assert "config default_provider" in output

    def test_verify_defaults_to_claude(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """No arg, no config: resolve_llm_method returns claude default."""
        resolve = MagicMock(return_value=("claude", "default"))

        result = run_verify(_probes(resolve), project_dir=str(tmp_path))

        resolve.assert_called_once_with(None)
        assert result == 0
        output = capsys.readouterr().out
        assert "claude" in output
        assert "default" in output
