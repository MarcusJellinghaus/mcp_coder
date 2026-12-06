"""Tests for check_base_branch_on_origin."""

from pathlib import Path
from unittest.mock import patch

from mcp_coder.workflow_utils.base_branch import check_base_branch_on_origin


class TestCheckBaseBranchOnOrigin:
    """Tests for check_base_branch_on_origin."""

    PROBE = "mcp_coder.workflow_utils.base_branch.probe_origin_branch"

    @staticmethod
    def _probe(
        exists: bool | None, stderr: str | None = "", error: str | None = None
    ) -> dict[str, object]:
        return {
            "success": exists is not None,
            "error": error,
            "returncode": 0 if exists is not None else 128,
            "stderr": stderr,
            "exists": exists,
        }

    def test_returns_none_when_branch_exists(self) -> None:
        """exists=True means the branch exists on origin."""
        project_dir = Path("/test/project")
        with patch(self.PROBE, return_value=self._probe(True)) as mock_probe:
            result = check_base_branch_on_origin(project_dir, "main")

        assert result is None
        mock_probe.assert_called_once_with(project_dir, "main")

    def test_returns_message_when_branch_missing(self) -> None:
        """exists=False without detail gives the bare message."""
        with patch(self.PROBE, return_value=self._probe(False, stderr="")):
            result = check_base_branch_on_origin(Path("/test/project"), "main")

        assert result == (
            "Base branch 'main' not found on origin; create and push it first"
        )

    def test_message_includes_stderr(self) -> None:
        """Origin unreachable includes git's stderr in the message."""
        probe = self._probe(None, stderr="fatal: could not read from remote\n")
        with patch(self.PROBE, return_value=probe):
            result = check_base_branch_on_origin(Path("/test/project"), "main")

        assert result is not None
        assert result.startswith("Base branch 'main' not found on origin")
        assert result.endswith("(fatal: could not read from remote)")

    def test_message_falls_back_to_error(self) -> None:
        """Without stderr, the probe's error is the detail."""
        probe = self._probe(
            None, stderr=None, error="Not a git repository: /test/project"
        )
        with patch(self.PROBE, return_value=probe):
            result = check_base_branch_on_origin(Path("/test/project"), "main")

        assert result is not None
        assert result.endswith("(Not a git repository: /test/project)")
