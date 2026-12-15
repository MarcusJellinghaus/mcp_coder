"""Tests for ``mcp_coder.install.setup_state.diagnose_setup``."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from mcp_coder.install.setup_state import (
    SetupCheckError,
    SetupCheckResult,
    diagnose_setup,
)
from mcp_coder.utils.setup_config import SetupConfig, SetupStep

_MOD = "mcp_coder.install.setup_state"


def _npm_ci(*, inputs: tuple[str, ...] = ()) -> SetupConfig:
    return SetupConfig((SetupStep(("npm", "ci"), None, None, 60, inputs),), "x.toml")


class TestDiagnoseSetup:
    """``diagnose_setup``."""

    def test_no_steps_has_no_state(self, tmp_path: Path) -> None:
        with patch(f"{_MOD}.check_setup") as check:
            problems, state = diagnose_setup(tmp_path, SetupConfig((), None))
        assert problems == []
        assert state is None
        check.assert_not_called()

    def test_current_state(self, tmp_path: Path) -> None:
        with (
            patch(f"{_MOD}.resolve_executable", return_value="/bin/npm"),
            patch(f"{_MOD}.check_setup", return_value=SetupCheckResult("current")),
        ):
            problems, state = diagnose_setup(tmp_path, _npm_ci())
        assert problems == []
        assert state == ("ok", "current", None)

    def test_outdated_state(self, tmp_path: Path) -> None:
        result = SetupCheckResult("outdated", "uv.lock changed")
        with (
            patch(f"{_MOD}.resolve_executable", return_value="/bin/npm"),
            patch(f"{_MOD}.check_setup", return_value=result),
        ):
            _, state = diagnose_setup(tmp_path, _npm_ci())
        assert state == ("warning", "outdated: uv.lock changed", None)

    def test_check_error_is_problem(self, tmp_path: Path) -> None:
        error = SetupCheckError("npm ci: check 'x' not found", timed_out=False)
        with (
            patch(f"{_MOD}.resolve_executable", return_value="/bin/npm"),
            patch(f"{_MOD}.check_setup", side_effect=error),
        ):
            _, state = diagnose_setup(tmp_path, _npm_ci())
        assert state == ("error", None, ("error", "npm ci: check 'x' not found"))

    def test_check_timeout_is_warning(self, tmp_path: Path) -> None:
        error = SetupCheckError("npm ci: check timed out after 60s", timed_out=True)
        with (
            patch(f"{_MOD}.resolve_executable", return_value="/bin/npm"),
            patch(f"{_MOD}.check_setup", side_effect=error),
        ):
            _, state = diagnose_setup(tmp_path, _npm_ci())
        assert state == (
            "warning",
            None,
            ("warning", "npm ci: check timed out after 60s"),
        )

    def test_static_problems(self, tmp_path: Path) -> None:
        resolver = MagicMock(return_value=None)
        with (
            patch(f"{_MOD}.resolve_executable", resolver),
            patch(f"{_MOD}.check_setup", return_value=SetupCheckResult("current")),
        ):
            problems, _ = diagnose_setup(tmp_path, _npm_ci(inputs=("a.lock",)))
        assert problems == [
            ("error", "npm ci: 'npm' not found"),
            ("warning", "npm ci: input 'a.lock' not found"),
        ]
