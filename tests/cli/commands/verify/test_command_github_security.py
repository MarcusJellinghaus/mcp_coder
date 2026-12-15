"""Orchestration test for the GITHUB SECURITY section.

The rows come from ``github_security_rows`` (mcp-workspace); this module only
checks that verify prints the section and keeps it exit-neutral.
"""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from .conftest import (
    _claude_ok,
    _minimal_llm_response,
    _mlflow_not_installed,
    fake_probes,
    run_verify,
)

_SECURITY_KEYS = (
    "dependabot_config",
    "dependabot_alerts",
    "dependabot_security_updates",
    "secret_scanning",
    "secret_scanning_push_protection",
    "codeql",
    "code_scanning_alerts",
)


class TestGithubSecuritySection:
    """Tests for the GITHUB SECURITY section wiring in execute_verify."""

    def test_section_is_exit_neutral_when_all_rows_fail(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Verify still returns 0 when every GITHUB SECURITY row fails."""
        probes = fake_probes(
            github_security_rows=MagicMock(
                return_value={
                    key: {"ok": False, "value": "disabled", "severity": "warning"}
                    for key in _SECURITY_KEYS
                }
            ),
            resolve_llm_method=MagicMock(return_value=("claude", "default")),
            verify_claude=MagicMock(return_value=_claude_ok()),
            verify_mlflow=MagicMock(return_value=_mlflow_not_installed()),
            prompt_llm=MagicMock(return_value=_minimal_llm_response()),
            resolve_mcp_config_path=MagicMock(return_value=None),
        )

        result = run_verify(probes, project_dir=str(tmp_path))
        output = capsys.readouterr().out

        assert result == 0
        assert "=== GITHUB SECURITY" in output
