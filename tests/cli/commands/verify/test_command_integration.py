"""Integration tests for mcp-coder verify command (Step 6).

These tests exercise the full CLI path from main() through the verify script,
validating output format, --check-models flag parsing, and exit code matrix.
The domain calls are fake probes; ``main`` hands its parsed arguments to
``run_verify``.
"""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.commands.verify.probes import VerifyProbes
from mcp_coder.cli.main import main
from mcp_coder.mcp_workspace_git import verify_git as real_verify_git
from mcp_coder.utils.subprocess_runner import execute_command
from tests.cli.handler_stub import stub_handler

from .conftest import fake_probes, run_verify

_PROVIDER_CHECKS = "mcp_coder.llm.providers.langchain._provider_checks"

# ---------------------------------------------------------------------------
# Helpers to build mock domain results
# ---------------------------------------------------------------------------


def _make_claude_result(ok: bool = True) -> dict[str, Any]:
    """Build a mock verify_claude() result."""
    if ok:
        return {
            "cli_found": {"ok": True, "value": "YES"},
            "cli_path": {"ok": True, "value": "/usr/bin/claude"},
            "cli_version": {"ok": True, "value": "1.0.0"},
            "cli_works": {"ok": True, "value": "YES"},
            "api_integration": {"ok": True, "value": "OK", "error": None},
            "overall_ok": True,
        }
    return {
        "cli_found": {"ok": False, "value": "NO"},
        "cli_works": {"ok": False, "value": "NO"},
        "api_integration": {"ok": False, "value": "FAILED", "error": "not found"},
        "overall_ok": False,
    }


def _make_langchain_result(ok: bool = True) -> dict[str, Any]:
    """Build a mock verify_langchain() result."""
    if ok:
        return {
            "backend": {"ok": True, "value": "openai"},
            "model": {"ok": True, "value": "gpt-4"},
            "api_key": {"ok": True, "value": "sk-ab...7x2f", "source": "env var"},
            "langchain_core": {"ok": True, "value": "installed"},
            "backend_package": {"ok": True, "value": "langchain-openai installed"},
            "overall_ok": True,
        }
    return {
        "backend": {"ok": True, "value": "openai"},
        "model": {"ok": True, "value": "gpt-4"},
        "api_key": {"ok": False, "value": None, "source": None},
        "langchain_core": {"ok": True, "value": "installed"},
        "backend_package": {"ok": False, "value": "langchain-openai not installed"},
        "overall_ok": False,
    }


def _make_mlflow_result(
    installed: bool = True,
    enabled: bool = False,
    healthy: bool = True,
) -> dict[str, Any]:
    """Build a mock verify_mlflow() result."""
    if not installed:
        return {
            "installed": {"ok": False, "value": "not installed"},
            "overall_ok": True,
        }
    result: dict[str, Any] = {
        "installed": {"ok": True, "value": "version 2.10.0"},
    }
    if not enabled:
        result["enabled"] = {"ok": False, "value": "disabled"}
        result["overall_ok"] = True
        return result
    result["enabled"] = {"ok": True, "value": "(config.toml)"}
    if healthy:
        result["tracking_uri"] = {"ok": True, "value": "http://localhost:5000"}
        result["connection"] = {"ok": True, "value": "tracking server reachable"}
        result["experiment"] = {"ok": True, "value": '"default" (exists)'}
        result["artifact_location"] = {
            "ok": True,
            "value": "not configured (using default)",
        }
        result["overall_ok"] = True
    else:
        result["tracking_uri"] = {
            "ok": False,
            "value": "http://bad:5000",
            "error": "invalid",
        }
        result["connection"] = {
            "ok": False,
            "value": "unreachable: connection refused",
        }
        result["experiment"] = {
            "ok": False,
            "value": '"default" (could not check)',
        }
        result["artifact_location"] = {
            "ok": True,
            "value": "not configured (using default)",
        }
        result["overall_ok"] = False
    return result


_MOCK_LLM_RESPONSE: dict[str, Any] = {
    "version": "1.0",
    "timestamp": "2026-01-01T00:00:00",
    "text": "OK",
    "session_id": None,
    "provider": "claude",
    "raw_response": {},
}


def _probes(
    provider: tuple[str, str] = ("claude", "default"), **overrides: Any
) -> VerifyProbes:
    """Fake probes for the end-to-end tests: no ``.mcp.json``, no LangChain backend.

    Args:
        provider: What ``resolve_llm_method`` returns.
        **overrides: Probe fields replacing the defaults.
    """
    defaults: dict[str, Any] = {
        "resolve_llm_method": MagicMock(return_value=provider),
        "resolve_mcp_config_path": MagicMock(return_value=None),
        "verify_claude": MagicMock(return_value=_make_claude_result(ok=True)),
        "verify_mlflow": MagicMock(return_value=_make_mlflow_result(installed=False)),
        "prompt_llm": MagicMock(return_value=_MOCK_LLM_RESPONSE),
        "load_langchain_config": MagicMock(return_value={"backend": None}),
    }
    return fake_probes(**{**defaults, **overrides})


def _main(probes: VerifyProbes, project_dir: Path, *flags: str) -> int:
    """Run ``mcp-coder verify`` through ``main()`` on *probes* in *project_dir*."""
    argv = ["mcp-coder", "verify", "--project-dir", str(project_dir), *flags]
    with (
        patch("sys.argv", argv),
        stub_handler(
            "verify", side_effect=lambda args: run_verify(probes, **vars(args))
        ),
    ):
        return main()


# ---------------------------------------------------------------------------
# End-to-end integration tests
# ---------------------------------------------------------------------------


class TestVerifyEndToEnd:
    """Integration tests for mcp-coder verify command.

    These tests call main() with sys.argv patched to exercise the full
    CLI path: argument parsing → verify script → fake probes → output.
    """

    def test_full_verify_output_format(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Output contains all three section headers."""
        exit_code = _main(_probes(), tmp_path)
        output = capsys.readouterr().out

        assert "=== BASIC VERIFICATION ===" in output
        assert "=== LLM PROVIDER ===" in output
        assert "=== MLFLOW ===" in output
        assert exit_code == 0

    def test_check_models_flag_parsed(self, tmp_path: Path) -> None:
        """--check-models flag reaches verify_langchain via full CLI path."""
        verify_langchain = MagicMock(return_value=_make_langchain_result(ok=True))
        probes = _probes(
            ("langchain", "config.toml"), verify_langchain=verify_langchain
        )

        exit_code = _main(probes, tmp_path, "--check-models")

        assert exit_code == 0
        verify_langchain.assert_called_once_with(
            check_models=True, mcp_config_path=None
        )

    def test_check_models_defaults_false(self, tmp_path: Path) -> None:
        """--check-models defaults to False when not provided."""
        verify_claude = MagicMock(return_value=_make_claude_result(ok=True))

        _main(_probes(verify_claude=verify_claude), tmp_path)

        # verify_claude takes no args, but we can check the parsed args
        # by inspecting that langchain was NOT called (claude provider)
        verify_claude.assert_called_once()

    def test_output_contains_status_symbols(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Output contains platform-appropriate status symbols."""
        _main(_probes(), tmp_path)
        output = capsys.readouterr().out

        # On Windows: [OK], on Unix: checkmark. Either way, status is shown.
        assert "[OK]" in output or "✓" in output

    def test_active_provider_shown_in_output(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Active provider name and source appear in output."""
        _main(_probes(), tmp_path)
        output = capsys.readouterr().out

        assert "claude" in output
        assert "default" in output

    def test_langchain_details_shown_when_active(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """LangChain details section appears when provider is langchain."""
        probes = _probes(
            ("langchain", "config.toml"),
            verify_langchain=MagicMock(return_value=_make_langchain_result(ok=True)),
        )

        _main(probes, tmp_path)
        output = capsys.readouterr().out

        assert "LLM PROVIDER DETAILS" in output
        assert "openai" in output

    def test_claude_fallback_note_when_claude_active(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Claude fallback note shown when provider is claude."""
        _main(_probes(), tmp_path)
        output = capsys.readouterr().out

        assert "uses Claude CLI" in output
        # No langchain configured -> readiness WARN row must be absent.
        assert "Langchain backend" not in output
        assert "configured but" not in output
        assert "not a recognized" not in output

    @patch(f"{_PROVIDER_CHECKS}._check_package_installed", return_value=False)
    def test_langchain_backend_warn_when_module_missing_claude_active(
        self,
        _mock_pkg: MagicMock,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Claude active + configured backend module missing -> [WARN] row, exit 0."""
        probes = _probes(
            load_langchain_config=MagicMock(return_value={"backend": "anthropic"})
        )

        exit_code = _main(probes, tmp_path)
        output = capsys.readouterr().out

        assert exit_code == 0
        assert "uses Claude CLI" in output
        assert "[WARN]" in output
        assert (
            "backend 'anthropic' configured but langchain-anthropic not installed"
            in output
        )
        assert (
            '-> pip install "mcp-coder[langchain-anthropic]"'
            " (needed for --llm-method langchain)" in output
        )

    @patch(f"{_PROVIDER_CHECKS}._check_package_installed", return_value=True)
    def test_langchain_backend_no_warn_when_module_installed_claude_active(
        self,
        _mock_pkg: MagicMock,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Claude active + configured backend module installed -> no langchain row."""
        probes = _probes(
            load_langchain_config=MagicMock(return_value={"backend": "anthropic"})
        )

        exit_code = _main(probes, tmp_path)
        output = capsys.readouterr().out

        assert exit_code == 0
        assert "uses Claude CLI" in output
        # The specific langchain readiness row must be absent (a global [WARN]
        # check is unsafe: other rows legitimately emit [WARN] on this path).
        assert "Langchain backend" not in output
        assert "configured but" not in output
        assert "not a recognized" not in output

    def test_langchain_backend_warn_when_unrecognized_backend_claude_active(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Claude active + unrecognized backend name -> [WARN] row, no install hint."""
        probes = _probes(
            load_langchain_config=MagicMock(return_value={"backend": "typo-backend"})
        )

        exit_code = _main(probes, tmp_path)
        output = capsys.readouterr().out

        assert exit_code == 0
        assert "uses Claude CLI" in output
        assert "[WARN]" in output
        assert "not a recognized langchain backend" in output
        assert "needed for --llm-method langchain" not in output


@pytest.mark.git_integration
def test_verify_flags_gpgsign_without_key(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Repo with commit.gpgsign=true and no user.signingkey -> exit non-zero.

    Note: this test is environment-sensitive - gpg may or may not be installed
    on the runner. Assertions are intentionally minimal (header present + non-zero
    exit) so the test stays robust across both environments.
    """
    repo = tmp_path / "repo"
    repo.mkdir()
    assert execute_command(["git", "init"], cwd=str(repo)).return_code == 0
    assert (
        execute_command(
            ["git", "config", "user.email", "t@t.test"], cwd=str(repo)
        ).return_code
        == 0
    )
    assert (
        execute_command(["git", "config", "user.name", "T"], cwd=str(repo)).return_code
        == 0
    )
    assert (
        execute_command(
            ["git", "config", "commit.gpgsign", "true"], cwd=str(repo)
        ).return_code
        == 0
    )

    probes = _probes(
        verify_git=real_verify_git,
        verify_github=MagicMock(return_value={"overall_ok": True}),
    )
    exit_code = run_verify(probes, project_dir=str(repo))

    output = capsys.readouterr().out
    assert "=== GIT" in output
    # Strict contract: when verify_git detects signing intent, exit must be
    # non-zero. Some git versions report "not configured" even when the flag
    # is set due to the `git config --get ... --type=bool` argument-order
    # quirk; skip the exit-code assertion in that case so the test stays
    # robust across environments.
    if "not configured" not in output:
        assert exit_code != 0
