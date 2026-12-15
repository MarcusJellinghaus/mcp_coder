"""Formatter switch + pre-flight tests for the review core loop.

The review loop formats only through the real
:func:`mcp_coder.workflow_steps.commit.run_formatters`, so the single
``[tool.mcp-coder] format_code`` gate governs it, including the whole-tree
round-log flush (``handoff.format_best_effort``). The shared ``env`` fixture
mocks ``steps.run_formatters`` and the autouse ``formatter_mocks`` fixture mocks
``handoff.format_best_effort``; tests here restore the real ones.
"""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from mcp_coder.workflow_steps import commit
from mcp_coder.workflows.review import handoff, steps
from mcp_coder.workflows.review.config import REVIEW_IMPLEMENTATION
from tests.workflows.review.conftest import _DISMISS, _TASKS, _resp, _reviewer, _run


def test_format_code_false_skips_formatter_in_tasks_round(
    env: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``format_code = false`` → a ``tasks`` round never calls the formatter."""
    monkeypatch.setattr(steps, "run_formatters", commit.run_formatters)
    monkeypatch.setattr(handoff, "format_best_effort", commit.format_best_effort)
    (tmp_path / "pyproject.toml").write_text(
        "[tool.mcp-coder]\nformat_code = false\n", encoding="utf-8"
    )
    wrapper = MagicMock(return_value=[])
    monkeypatch.setattr(commit, "run_binding", wrapper)
    env.prompt_llm.side_effect = [
        _reviewer(),
        _resp(_TASKS),
        _reviewer("applied"),
        _reviewer(),
        _resp(_DISMISS),
    ]

    result = _run(tmp_path)

    assert result == 0
    env.commit_changes.assert_called_once()
    wrapper.assert_not_called()


def test_formatter_config_error_fails_before_any_llm_call(
    env: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unresolvable formatter → ``general`` failure; the reviewer never runs."""
    calls: list[tuple[Path, bool]] = []

    def _check(project_dir: Path, warn_legacy_key: bool = False) -> str:
        calls.append((project_dir, warn_legacy_key))
        return "No formatter declared: X"

    monkeypatch.setattr(steps, "check_formatter_config", _check)

    result = _run(tmp_path)

    assert result == 1
    assert calls == [(tmp_path, True)]
    env.handle_workflow_failure.assert_called_once()
    failure, comment = env.handle_workflow_failure.call_args.args[:2]
    assert failure.category == REVIEW_IMPLEMENTATION.failure_labels["general"]
    assert "**Error:** No formatter declared: X" in comment
    assert "**Category:** General" in comment
    assert "**Stage:** Implementation Review" in comment
    env.prompt_llm.assert_not_called()
