"""The CI helpers name their LLM calls for the MLflow step log."""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

from mcp_coder.workflow_steps.ci import CIFixConfig, _run_ci_analysis, _run_ci_fix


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


@patch("mcp_coder.workflow_steps.ci.store_session")
@patch("mcp_coder.workflow_steps.ci.prompt_llm")
@patch(
    "mcp_coder.workflow_steps.ci.get_prompt_with_substitutions",
    return_value="analysis prompt",
)
def test_ci_analysis_step_name_counts_from_one(
    _mock_get_prompt: MagicMock,
    mock_prompt_llm: MagicMock,
    _mock_store: MagicMock,
) -> None:
    """The first analysis attempt is logged as ci_analysis_1."""
    mock_prompt_llm.return_value = {"text": "analysis response"}

    _run_ci_analysis(_make_config(), _make_failed_summary(), fix_attempt=0)

    assert mock_prompt_llm.call_args.kwargs["step_name"] == "ci_analysis_1"


@patch("mcp_coder.workflow_steps.ci.push_changes", return_value=True)
@patch("mcp_coder.workflow_steps.ci.commit_changes", return_value=True)
@patch("mcp_coder.workflow_steps.ci.run_formatters", return_value=True)
@patch("mcp_coder.workflow_steps.ci.store_session")
@patch("mcp_coder.workflow_steps.ci.prompt_llm")
@patch("mcp_coder.workflow_steps.ci.resolve_prompt_slots", return_value={})
@patch("mcp_coder.workflow_steps.ci.get_prompt", return_value="fix prompt")
def test_ci_fix_step_name_counts_from_one(
    _mock_get_prompt: MagicMock,
    _mock_slots: MagicMock,
    mock_prompt_llm: MagicMock,
    _mock_store: MagicMock,
    _mock_format: MagicMock,
    _mock_commit: MagicMock,
    _mock_push: MagicMock,
) -> None:
    """The second fix attempt is logged as ci_fix_2."""
    mock_prompt_llm.return_value = {"text": "fix response"}

    _run_ci_fix(_make_config(), "problem", fix_attempt=1)

    assert mock_prompt_llm.call_args.kwargs["step_name"] == "ci_fix_2"
