"""Tests for the CI check-and-fix workflow step (workflow_steps/ci.py)."""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.llm.interface import LLMTimeoutError
from mcp_coder.llm.providers.claude.claude_code_cli import McpServersUnavailableError
from mcp_coder.workflow_steps.ci import (
    CIFixConfig,
    _run_ci_analysis,
    _run_ci_fix,
)


def _make_config() -> CIFixConfig:
    """Build a minimal CIFixConfig for exercising the analysis/fix helpers."""
    return CIFixConfig(
        project_dir=Path("/test/project"),
        provider="claude",
        env_vars={},
        mcp_config=None,
        settings_file=None,
    )


def _make_failed_summary() -> dict[str, Any]:
    """Build a minimal failed-jobs summary for _run_ci_analysis."""
    return {
        "job_name": "build",
        "step_name": "pytest",
        "other_failed_jobs": [],
        "log_excerpt": "some failing log",
    }


class TestDefaultPromptHeaders:
    """Characterization: default headers reach get_prompt_with_substitutions."""

    @patch("mcp_coder.workflow_steps.ci.store_session")
    @patch("mcp_coder.workflow_steps.ci.prompt_llm")
    @patch("mcp_coder.workflow_steps.ci.get_prompt_with_substitutions")
    def test_analysis_uses_default_header(
        self,
        mock_get_prompt: MagicMock,
        mock_prompt_llm: MagicMock,
        _mock_store: MagicMock,
    ) -> None:
        """The analysis phase loads the "CI Failure Analysis Prompt" header."""
        mock_get_prompt.return_value = "analysis prompt"
        mock_prompt_llm.return_value = {"text": "analysis response"}

        _run_ci_analysis(_make_config(), _make_failed_summary(), fix_attempt=0)

        header = mock_get_prompt.call_args.args[1]
        assert header == "CI Failure Analysis Prompt"

    @patch("mcp_coder.workflow_steps.ci.push_changes", return_value=True)
    @patch("mcp_coder.workflow_steps.ci.commit_changes", return_value=True)
    @patch("mcp_coder.workflow_steps.ci.run_formatters", return_value=True)
    @patch("mcp_coder.workflow_steps.ci.store_session")
    @patch("mcp_coder.workflow_steps.ci.prompt_llm")
    @patch("mcp_coder.workflow_steps.ci.resolve_prompt_slots", return_value={})
    @patch("mcp_coder.workflow_steps.ci.get_prompt")
    def test_fix_uses_default_header(
        self,
        mock_get_prompt: MagicMock,
        _mock_slots: MagicMock,
        mock_prompt_llm: MagicMock,
        _mock_store: MagicMock,
        _mock_format: MagicMock,
        _mock_commit: MagicMock,
        _mock_push: MagicMock,
    ) -> None:
        """The fix phase loads the "CI Fix Prompt" header."""
        mock_get_prompt.return_value = "fix prompt"
        mock_prompt_llm.return_value = {"text": "fix response"}

        _run_ci_fix(_make_config(), "problem", fix_attempt=0)

        header = mock_get_prompt.call_args.args[1]
        assert header == "CI Fix Prompt"


class TestDefaultSessionDir:
    """Characterization: sessions stored under .mcp-coder/implement_sessions."""

    @patch("mcp_coder.workflow_steps.ci.store_session")
    @patch("mcp_coder.workflow_steps.ci.prompt_llm")
    @patch("mcp_coder.workflow_steps.ci.get_prompt_with_substitutions")
    def test_analysis_session_dir(
        self,
        mock_get_prompt: MagicMock,
        mock_prompt_llm: MagicMock,
        mock_store: MagicMock,
    ) -> None:
        """Analysis sessions are stored under .mcp-coder/implement_sessions."""
        mock_get_prompt.return_value = "analysis prompt"
        mock_prompt_llm.return_value = {"text": "analysis response"}

        _run_ci_analysis(_make_config(), _make_failed_summary(), fix_attempt=0)

        store_path = mock_store.call_args.kwargs["store_path"]
        assert store_path.endswith(str(Path(".mcp-coder") / "implement_sessions"))


class TestRunCiAnalysisPropagatesLlmFailures:
    """_run_ci_analysis re-raises the two typed LLM failures (Decision 9)."""

    @patch("mcp_coder.workflow_steps.ci.prompt_llm")
    @patch(
        "mcp_coder.workflow_steps.ci.get_prompt_with_substitutions",
        return_value="analysis prompt",
    )
    def test_llm_timeout_propagates(
        self, _mock_prompt: MagicMock, mock_prompt_llm: MagicMock
    ) -> None:
        """LLMTimeoutError is NOT swallowed to None; it propagates out."""
        mock_prompt_llm.side_effect = LLMTimeoutError("timed out")

        with pytest.raises(LLMTimeoutError):
            _run_ci_analysis(_make_config(), _make_failed_summary(), fix_attempt=0)

    @patch("mcp_coder.workflow_steps.ci.prompt_llm")
    @patch(
        "mcp_coder.workflow_steps.ci.get_prompt_with_substitutions",
        return_value="analysis prompt",
    )
    def test_mcp_unavailable_propagates(
        self, _mock_prompt: MagicMock, mock_prompt_llm: MagicMock
    ) -> None:
        """McpServersUnavailableError is NOT swallowed to None; it propagates out."""
        mock_prompt_llm.side_effect = McpServersUnavailableError(
            "MCP servers unavailable",
            {"mcp-tools-py": "failed"},
        )

        with pytest.raises(McpServersUnavailableError):
            _run_ci_analysis(_make_config(), _make_failed_summary(), fix_attempt=0)

    @patch(
        "mcp_coder.workflow_steps.ci.prompt_llm",
        side_effect=RuntimeError("boom"),
    )
    @patch(
        "mcp_coder.workflow_steps.ci.get_prompt_with_substitutions",
        return_value="analysis prompt",
    )
    def test_generic_exception_still_soft_fails(
        self, _mock_prompt: MagicMock, _mock_prompt_llm: MagicMock
    ) -> None:
        """A generic exception is still soft-swallowed to None (unchanged)."""
        result = _run_ci_analysis(_make_config(), _make_failed_summary(), fix_attempt=0)
        assert result is None


class TestRunCiFixAbsorbsLlmFailures:
    """_run_ci_fix absorbs the two typed LLM failures into one failed attempt."""

    @patch("mcp_coder.workflow_steps.ci.prompt_llm")
    @patch("mcp_coder.workflow_steps.ci.get_prompt", return_value="fix prompt")
    def test_llm_timeout_absorbed_as_false(
        self, _mock_prompt: MagicMock, mock_prompt_llm: MagicMock
    ) -> None:
        """LLMTimeoutError becomes a single failed attempt (return False)."""
        mock_prompt_llm.side_effect = LLMTimeoutError("timed out")

        result = _run_ci_fix(_make_config(), "problem", fix_attempt=0)
        assert result is False

    @patch("mcp_coder.workflow_steps.ci.prompt_llm")
    @patch("mcp_coder.workflow_steps.ci.get_prompt", return_value="fix prompt")
    def test_mcp_unavailable_absorbed_as_false(
        self, _mock_prompt: MagicMock, mock_prompt_llm: MagicMock
    ) -> None:
        """McpServersUnavailableError becomes a single failed attempt (return False)."""
        mock_prompt_llm.side_effect = McpServersUnavailableError(
            "MCP servers unavailable",
            {"mcp-tools-py": "failed"},
        )

        result = _run_ci_fix(_make_config(), "problem", fix_attempt=0)
        assert result is False
