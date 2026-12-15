"""Display of Claude auth failures in ``verify`` (issue #33).

The Test prompt row shows the CLI's own text, prefixed once by the login hint.
"""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mcp_coder.llm.types import LLMAuthError
from tests.logged_out_capture import AUTH_HINT, AUTH_MESSAGE, CLI_TEXT

from .conftest import (
    _claude_ok,
    _github_ok_default,
    _mlflow_not_installed,
    fake_probes,
    run_verify,
)


class TestVerifyAuthDisplay:
    """``mcp-coder verify`` shows the hinted CLI text on the Test prompt row."""

    def test_test_prompt_row_shows_hinted_cli_text(
        self,
        capsys: pytest.CaptureFixture[str],
        tmp_path: Path,
    ) -> None:
        """One Test prompt line carries the CLI text with the hint once."""
        probes = fake_probes(
            resolve_mcp_config_path=MagicMock(return_value=None),
            verify_github=MagicMock(return_value=_github_ok_default()),
            resolve_llm_method=MagicMock(return_value=("claude", "default")),
            verify_claude=MagicMock(return_value=_claude_ok()),
            verify_mlflow=MagicMock(return_value=_mlflow_not_installed()),
            prompt_llm=MagicMock(side_effect=LLMAuthError(AUTH_MESSAGE)),
        )

        result = run_verify(probes, project_dir=str(tmp_path))
        output = capsys.readouterr().out

        assert result == 1
        rows = [line for line in output.splitlines() if "Test prompt" in line]
        assert len(rows) == 1
        assert CLI_TEXT in rows[0]
        assert rows[0].count(AUTH_HINT) == 1
        assert f"FAILED (LLMAuthError: {AUTH_MESSAGE})" in rows[0]
