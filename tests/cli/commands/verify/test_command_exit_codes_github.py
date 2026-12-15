"""Exit code of verify for the GITHUB section."""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from .conftest import fake_probes, run_verify_err_sections


def _run_with_github(
    github: dict[str, Any],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    *,
    provider: tuple[str, str] = ("claude", "default"),
) -> tuple[int, set[str]]:
    probes = fake_probes(
        verify_github=MagicMock(return_value=github),
        resolve_llm_method=MagicMock(return_value=provider),
    )
    return run_verify_err_sections(probes, tmp_path, capsys)


_GITHUB_FAIL: dict[str, Any] = {
    "token_configured": {"ok": False, "value": "missing"},
    "overall_ok": False,
}


class TestGitHubExitCode:
    """A GITHUB [ERR] row exits 1; warning-only GITHUB sections exit 0."""

    def test_github_failure_returns_exit_1(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        assert _run_with_github(_GITHUB_FAIL, tmp_path, capsys) == (1, {"GITHUB"})

    def test_github_failure_exit_1_with_langchain(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        langchain = ("langchain", "config.toml")
        assert _run_with_github(_GITHUB_FAIL, tmp_path, capsys, provider=langchain) == (
            1,
            {"GITHUB"},
        )

    def test_github_ok_does_not_affect_exit(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        github = {
            "token_configured": {"ok": True, "value": "configured"},
            "overall_ok": True,
        }
        assert _run_with_github(github, tmp_path, capsys) == (0, set())

    def test_github_host_unreachable_warns_only(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        github = {
            "network_proxy": {
                "ok": False,
                "value": "api.github.com unreachable",
                "severity": "warning",
            },
            "overall_ok": True,
        }
        assert _run_with_github(github, tmp_path, capsys) == (0, set())

    def test_unverifiable_branch_protection_does_not_affect_exit(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Branch-protection rows with ok=None render as [WARN] only."""
        row = {
            "ok": None,
            "value": "not verifiable — token lacks Administration: Read",
            "error": (
                "get_protection failed: HTTP 403: "
                "Resource not accessible by personal access token"
            ),
            "severity": "warning",
        }
        github = {
            "token_configured": {
                "ok": True,
                "value": "configured (scopes: unknown)",
                "severity": "error",
            },
            "repo_accessible": {
                "ok": True,
                "value": "accessible",
                "severity": "error",
            },
            "branch_protection": dict(row),
            "ci_checks_required": dict(row),
            "strict_mode": dict(row),
            "force_push": dict(row),
            "branch_deletion": dict(row),
            "overall_ok": True,
        }
        assert _run_with_github(github, tmp_path, capsys) == (0, set())
