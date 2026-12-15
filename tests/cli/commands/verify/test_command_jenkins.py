"""Tests for the JENKINS sections inside execute_verify: placement and exit code."""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.cli.commands.verify.probes import VerifyProbes
from tests.jenkins_operations.test_verify_jenkins import _BASE_URL, _DOCS

from .conftest import (
    _claude_ok,
    _mcp_servers_ok,
    _minimal_llm_response,
    _mlflow_not_installed,
    fake_probes,
    run_verify,
)


def _jenkins_probes(
    server_result: dict[str, Any], jobs_result: dict[str, Any]
) -> VerifyProbes:
    """Fake probes with every non-Jenkins check green and the given Jenkins result.

    Args:
        server_result: JENKINS section dict returned by ``verify_jenkins``.
        jobs_result: JENKINS JOBS section dict returned by ``verify_jenkins``.
    """
    return fake_probes(
        verify_jenkins=MagicMock(return_value=(server_result, jobs_result)),
        resolve_llm_method=MagicMock(return_value=("claude", "default")),
        verify_claude=MagicMock(return_value=_claude_ok()),
        verify_mlflow=MagicMock(return_value=_mlflow_not_installed()),
        prepare_llm_environment=MagicMock(return_value={}),
        prompt_llm=MagicMock(return_value=_minimal_llm_response()),
        resolve_mcp_config_path=MagicMock(return_value=None),
        verify_mcp_servers=MagicMock(return_value=_mcp_servers_ok()),
    )


class TestJenkinsOrchestration:
    """execute_verify prints JENKINS between GITHUB and BASIC VERIFICATION."""

    def test_sections_print_between_github_and_basic_verification(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        server_result: dict[str, Any] = {
            "server": {"ok": True, "value": f"{_BASE_URL} reachable"},
            "overall_ok": True,
        }
        jobs_result: dict[str, Any] = {
            "my-repo": {"ok": True, "value": "Build"},
            "overall_ok": True,
        }

        exit_code = run_verify(
            _jenkins_probes(server_result, jobs_result), project_dir=str(tmp_path)
        )

        lines = capsys.readouterr().out.splitlines()

        def index(prefix: str) -> int:
            return next(i for i, line in enumerate(lines) if line.startswith(prefix))

        assert (
            index("=== GITHUB ")
            < index("=== JENKINS ")
            < index("=== JENKINS JOBS ")
            < index("=== BASIC VERIFICATION ")
        )
        assert exit_code == 0


def _server_section(ok: bool) -> dict[str, Any]:
    """Build a JENKINS section dict that passes or fails."""
    if ok:
        return {
            "server": {"ok": True, "value": f"{_BASE_URL} reachable"},
            "overall_ok": True,
        }
    return {
        "server": {
            "ok": False,
            "value": _BASE_URL,
            "error": "unreachable",
            "install_hint": _DOCS,
        },
        "overall_ok": False,
    }


def _jobs_section(ok: bool) -> dict[str, Any]:
    """Build a JENKINS JOBS section dict that passes or fails."""
    if ok:
        return {"my-repo": {"ok": True, "value": "Build"}, "overall_ok": True}
    return {
        "my-repo": {
            "ok": False,
            "value": "Build",
            "error": "404 on 'Build'",
            "install_hint": _DOCS,
        },
        "overall_ok": False,
    }


class TestJenkinsExitCodeWiring:
    """A failing Jenkins section must make ``mcp-coder verify`` exit 1."""

    @pytest.mark.parametrize(
        "server_ok,jobs_ok,expected",
        [
            pytest.param(True, True, 0, id="both-pass"),
            pytest.param(False, None, 1, id="server-row-fails"),
            pytest.param(True, False, 1, id="job-row-fails"),
        ],
    )
    def test_exit_code(
        self, tmp_path: Path, server_ok: bool, jobs_ok: bool | None, expected: int
    ) -> None:
        """A failed row in either section propagates to the process exit code."""
        # jobs_ok None mirrors verify_jenkins(): no job rows when the server fails.
        jobs_result = {} if jobs_ok is None else _jobs_section(jobs_ok)
        probes = _jenkins_probes(_server_section(server_ok), jobs_result)

        assert run_verify(probes, project_dir=str(tmp_path)) == expected

    def test_unconfigured_jenkins_is_exit_neutral(self, tmp_path: Path) -> None:
        """No [jenkins] section -> no rows, no effect on the exit code."""
        assert run_verify(_jenkins_probes({}, {}), project_dir=str(tmp_path)) == 0
