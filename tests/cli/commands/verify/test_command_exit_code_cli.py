"""Exit code of a whole verify run, and the CLI path from ``main()``."""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.main import main
from mcp_coder.llm.providers.langchain._config_diagnostics import ResolvedTarget
from mcp_coder.llm.providers.langchain.verification import (
    verify_langchain as real_verify_langchain,
)

from .conftest import fake_probes, run_verify

_LC_VERIFY = "mcp_coder.llm.providers.langchain.verification"
_PROVIDER_CHECKS = "mcp_coder.llm.providers.langchain._provider_checks"

_CLAUDE_BROKEN: dict[str, Any] = {
    "cli_found": {"ok": False, "value": "NO"},
    "overall_ok": False,
}


class TestRunVerifyExitCode:
    """A verify run returns 1 exactly when a section printed [ERR]."""

    def test_err_row_returns_1(self, tmp_path: Path) -> None:
        probes = fake_probes(verify_claude=MagicMock(return_value=_CLAUDE_BROKEN))
        assert run_verify(probes, project_dir=str(tmp_path)) == 1

    def test_no_err_row_returns_0(self, tmp_path: Path) -> None:
        assert run_verify(fake_probes(), project_dir=str(tmp_path)) == 0

    def test_malformed_mcp_config_exit_1(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A real malformed .mcp.json prints MCP CONFIG [ERR] and exits 1."""
        mcp_json = tmp_path / ".mcp.json"
        mcp_json.write_text("{not json", encoding="utf-8")
        prompt_llm = MagicMock()
        probes = fake_probes(
            resolve_mcp_config_path=MagicMock(return_value=str(mcp_json)),
            prompt_llm=prompt_llm,
        )
        assert run_verify(probes, project_dir=str(tmp_path)) == 1
        mcp_row = next(
            line for line in capsys.readouterr().out.splitlines() if ".mcp.json" in line
        )
        assert "[ERR]" in mcp_row
        prompt_llm.assert_not_called()


class TestMainExitCode:
    """The CLI returns the exit code of ``execute_verify``."""

    def test_main_returns_execute_verify_exit_code(self, tmp_path: Path) -> None:
        argv = ["mcp-coder", "verify", "--project-dir", str(tmp_path)]
        with (
            patch("sys.argv", argv),
            patch("mcp_coder.cli.main.execute_verify", return_value=1) as verify,
        ):
            assert main() == 1
        verify.assert_called_once()


class TestContractViolationExitCode:
    """A contract violation found deep in the provider must exit 1.

    ``verify_langchain`` is the real one: a finding produced in the provider
    must reach an ``[ERR]`` row. ``_load_langchain_config`` is patched on the
    *verification* module, which holds its own binding from a module-level
    ``from . import`` — patching the package attribute would not be seen.
    """

    _CREDENTIAL_VARS = (
        "OPENAI_API_KEY",
        "AZURE_OPENAI_API_KEY",
        "AZURE_OPENAI_AD_TOKEN",
        "AZURE_OPENAI_ENDPOINT",
        "OPENAI_BASE_URL",
        "OPENAI_API_BASE",
    )

    def _run(
        self,
        config: dict[str, Any],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> int:
        """Run verify with a real verify_langchain over *config*."""
        for var in self._CREDENTIAL_VARS:
            monkeypatch.delenv(var, raising=False)
        probes = fake_probes(
            resolve_llm_method=MagicMock(return_value=("langchain", "config.toml")),
            verify_langchain=real_verify_langchain,
            load_langchain_config=MagicMock(return_value=config),
        )
        with (
            patch(f"{_LC_VERIFY}._load_langchain_config", return_value=config),
            patch(f"{_PROVIDER_CHECKS}._check_package_installed", return_value=True),
            patch(
                f"{_PROVIDER_CHECKS}.resolve_target",
                return_value=ResolvedTarget("(not configured)", "unverified", False),
            ),
        ):
            return run_verify(probes, project_dir=str(tmp_path))

    def test_azure_without_base_url_exits_1(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Case 1 end to end: exit 1, with the cause printed."""
        config = {
            "provider": "langchain",
            "backend": "openai",
            "model": "gpt-4o",
            "api_key": "sk-abcd1234wxyz5678",
            "base_url": None,
            "api_version": "2024-02-01",
        }
        exit_code = self._run(config, tmp_path, monkeypatch)
        output = capsys.readouterr().out

        assert exit_code == 1
        assert "AZURE_OPENAI_ENDPOINT" in output

    def test_sound_config_still_exits_0(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """The same path with the contract satisfied must not regress to 1."""
        config = {
            "provider": "langchain",
            "backend": "openai",
            "model": "gpt-4o",
            "api_key": "sk-abcd1234wxyz5678",
            "base_url": None,
            "api_version": None,
        }
        assert self._run(config, tmp_path, monkeypatch) == 0
