"""Exit code of verify for the GIT section."""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from .conftest import fake_probes, run_verify_err_sections


def _run_with_git(
    git: dict[str, Any], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> tuple[int, set[str]]:
    probes = fake_probes(verify_git=MagicMock(return_value=git))
    return run_verify_err_sections(probes, tmp_path, capsys)


class TestGitExitCode:
    """A GIT [ERR] row exits 1; passing or empty GIT sections exit 0."""

    def test_git_failure_returns_exit_1(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        git = {
            "git_repo": {"ok": False, "value": "not a git repository"},
            "overall_ok": False,
        }
        assert _run_with_git(git, tmp_path, capsys) == (1, {"GIT"})

    def test_git_ok_does_not_affect_exit(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        git = {"git_repo": {"ok": True, "value": "found"}, "overall_ok": True}
        assert _run_with_git(git, tmp_path, capsys) == (0, set())

    def test_git_warning_does_not_affect_exit(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        git = {
            "signing_intent": {"ok": False, "value": "off", "severity": "warning"},
            "overall_ok": True,
        }
        assert _run_with_git(git, tmp_path, capsys) == (0, set())
