"""Exit-code tests that run the full CLI path from main() through execute_verify()."""

from typing import Any
from unittest.mock import patch

import pytest

from mcp_coder.cli.main import main
from mcp_coder.llm.providers.langchain._config_diagnostics import ResolvedTarget
from tests.cli.commands.test_verify_exit_codes import (
    _make_claude_result,
    _make_langchain_result,
    _make_mlflow_result,
)

_LC_VERIFY = "mcp_coder.llm.providers.langchain.verification"
_PROVIDER_CHECKS = "mcp_coder.llm.providers.langchain._provider_checks"
_LC_CONFIG = "mcp_coder.llm.providers.langchain._config_source"
_VERIFY = "mcp_coder.cli.commands.verify"

# ---------------------------------------------------------------------------
# Exit code matrix tests
# ---------------------------------------------------------------------------

_MOCK_LLM_RESPONSE: dict[str, Any] = {
    "version": "1.0",
    "timestamp": "2026-01-01T00:00:00",
    "text": "OK",
    "session_id": None,
    "provider": "claude",
    "raw_response": {},
}


class TestExitCodeMatrix:
    """Exhaustive exit code scenarios via full CLI path.

    These tests validate the 8 exit code scenarios described in the spec.
    """

    def _run_verify(
        self,
        provider: tuple[str, str],
        claude_ok: bool,
        langchain_ok: bool | None,
        mlflow_installed: bool,
        mlflow_enabled: bool = False,
        mlflow_healthy: bool = True,
        mcp_config_path: str | None = None,
    ) -> int:
        """Run main() with mocked domain functions and return exit code.

        ``mcp_config_path`` overrides ``resolve_mcp_config_path`` (default None
        skips the MCP CONFIG block). When it points at a real ``.mcp.json``,
        ``_validate_mcp_config`` is left un-mocked so the real parse runs — the
        hard-fail short-circuit then keeps the un-mocked ``parse_claude_mcp_list``
        / ``verify_mcp_servers`` from being reached, so the case stays fast.
        """
        with (
            patch("sys.argv", ["mcp-coder", "verify"]),
            patch(
                f"{_VERIFY}.prompt_llm",
                return_value=_MOCK_LLM_RESPONSE,
            ),
            patch(f"{_VERIFY}.log_to_mlflow", create=True),
            patch(
                f"{_VERIFY}.resolve_mcp_config_path",
                return_value=mcp_config_path,
            ),
            patch(
                f"{_VERIFY}.resolve_llm_method",
                return_value=provider,
            ),
            patch(
                f"{_LC_CONFIG}._load_langchain_config",
                return_value={"backend": None},
            ),
            patch(
                f"{_VERIFY}.verify_claude",
                return_value=_make_claude_result(ok=claude_ok),
            ),
            patch(
                f"{_LC_VERIFY}.verify_langchain",
                return_value=_make_langchain_result(
                    ok=langchain_ok if langchain_ok is not None else True,
                ),
            ),
            patch(
                f"{_VERIFY}.verify_mlflow",
                return_value=_make_mlflow_result(
                    installed=mlflow_installed,
                    enabled=mlflow_enabled,
                    healthy=mlflow_healthy,
                ),
            ),
            patch(
                f"{_VERIFY}.verify_github",
                return_value={
                    "token_configured": {"ok": True, "value": "configured"},
                    "overall_ok": True,
                },
            ),
        ):
            return main()

    def test_claude_active_claude_ok(self) -> None:
        """provider=claude, Claude works -> exit 0."""
        assert (
            self._run_verify(
                provider=("claude", "default"),
                claude_ok=True,
                langchain_ok=None,
                mlflow_installed=False,
            )
            == 0
        )

    def test_claude_active_claude_broken(self) -> None:
        """provider=claude, Claude broken -> exit 1."""
        assert (
            self._run_verify(
                provider=("claude", "default"),
                claude_ok=False,
                langchain_ok=None,
                mlflow_installed=False,
            )
            == 1
        )

    def test_langchain_active_langchain_ok_claude_broken(self) -> None:
        """provider=langchain, LangChain works, Claude broken -> exit 0 (informational)."""
        assert (
            self._run_verify(
                provider=("langchain", "config.toml"),
                claude_ok=False,
                langchain_ok=True,
                mlflow_installed=False,
            )
            == 0
        )

    def test_langchain_active_langchain_broken(self) -> None:
        """provider=langchain, LangChain broken -> exit 1."""
        assert (
            self._run_verify(
                provider=("langchain", "config.toml"),
                claude_ok=True,
                langchain_ok=False,
                mlflow_installed=False,
            )
            == 1
        )

    def test_mlflow_enabled_and_broken(self) -> None:
        """MLflow enabled but misconfigured -> exit 1 regardless of provider."""
        assert (
            self._run_verify(
                provider=("claude", "default"),
                claude_ok=True,
                langchain_ok=None,
                mlflow_installed=True,
                mlflow_enabled=True,
                mlflow_healthy=False,
            )
            == 1
        )

    def test_mlflow_not_installed(self) -> None:
        """MLflow not installed -> exit 0 (informational)."""
        assert (
            self._run_verify(
                provider=("claude", "default"),
                claude_ok=True,
                langchain_ok=None,
                mlflow_installed=False,
            )
            == 0
        )

    def test_mlflow_disabled(self) -> None:
        """MLflow installed but disabled -> exit 0 (informational)."""
        assert (
            self._run_verify(
                provider=("claude", "default"),
                claude_ok=True,
                langchain_ok=None,
                mlflow_installed=True,
                mlflow_enabled=False,
            )
            == 0
        )

    def test_mlflow_enabled_and_healthy(self) -> None:
        """MLflow enabled and all checks pass -> exit 0."""
        assert (
            self._run_verify(
                provider=("claude", "default"),
                claude_ok=True,
                langchain_ok=None,
                mlflow_installed=True,
                mlflow_enabled=True,
                mlflow_healthy=True,
            )
            == 0
        )

    def test_malformed_mcp_config_exit_1(self, tmp_path: Any) -> None:
        """Malformed .mcp.json -> real _validate_mcp_config -> exit 1 (full wiring).

        Exercises the end-to-end path: resolve_mcp_config_path points at a real
        malformed file, the un-mocked _validate_mcp_config returns False,
        mcp_config_ok threads into _compute_exit_code, and the CLI returns 1.
        """
        mcp_json = tmp_path / ".mcp.json"
        mcp_json.write_text("{not json", encoding="utf-8")
        assert (
            self._run_verify(
                provider=("claude", "default"),
                claude_ok=True,
                langchain_ok=None,
                mlflow_installed=False,
                mcp_config_path=str(mcp_json),
            )
            == 1
        )


class TestContractViolationExitCode:
    """A contract violation must exit 1 through the *whole* CLI path.

    Unlike every other class here, ``verify_langchain`` is left un-mocked: the
    point is that a finding produced deep in the provider reaches
    ``overall_ok`` and then ``_compute_exit_code``. ``_load_langchain_config``
    is patched on the *verification* module, which holds its own binding from a
    module-level ``from . import`` — patching the package attribute would not
    be seen.
    """

    _CREDENTIAL_VARS = (
        "OPENAI_API_KEY",
        "AZURE_OPENAI_API_KEY",
        "AZURE_OPENAI_AD_TOKEN",
        "AZURE_OPENAI_ENDPOINT",
        "OPENAI_BASE_URL",
        "OPENAI_API_BASE",
    )

    def _run(self, config: dict[str, Any]) -> int:
        """Run main() with a real verify_langchain over *config*."""
        with (
            patch("sys.argv", ["mcp-coder", "verify"]),
            patch(f"{_VERIFY}.prompt_llm", return_value=_MOCK_LLM_RESPONSE),
            patch(f"{_VERIFY}.log_to_mlflow", create=True),
            patch(f"{_VERIFY}.resolve_mcp_config_path", return_value=None),
            patch(
                f"{_VERIFY}.resolve_llm_method",
                return_value=("langchain", "config.toml"),
            ),
            patch(f"{_LC_CONFIG}._load_langchain_config", return_value=config),
            patch(f"{_LC_VERIFY}._load_langchain_config", return_value=config),
            patch(f"{_PROVIDER_CHECKS}._check_package_installed", return_value=True),
            patch(
                f"{_PROVIDER_CHECKS}.resolve_target",
                return_value=ResolvedTarget("(not configured)", "unverified", False),
            ),
            patch(f"{_VERIFY}.verify_claude", return_value=_make_claude_result()),
            patch(
                f"{_VERIFY}.verify_mlflow",
                return_value=_make_mlflow_result(installed=False),
            ),
            patch(
                f"{_VERIFY}.verify_github",
                return_value={
                    "token_configured": {"ok": True, "value": "configured"},
                    "overall_ok": True,
                },
            ),
        ):
            return main()

    def test_azure_without_base_url_exits_1(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Case 1 end to end: exit 1, with the cause printed."""
        for var in self._CREDENTIAL_VARS:
            monkeypatch.delenv(var, raising=False)
        exit_code = self._run(
            {
                "provider": "langchain",
                "backend": "openai",
                "model": "gpt-4o",
                "api_key": "sk-abcd1234wxyz5678",
                "base_url": None,
                "api_version": "2024-02-01",
            }
        )
        output = capsys.readouterr().out

        assert exit_code == 1
        assert "AZURE_OPENAI_ENDPOINT" in output

    def test_sound_config_still_exits_0(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The same path with the contract satisfied must not regress to 1."""
        for var in self._CREDENTIAL_VARS:
            monkeypatch.delenv(var, raising=False)
        assert (
            self._run(
                {
                    "provider": "langchain",
                    "backend": "openai",
                    "model": "gpt-4o",
                    "api_key": "sk-abcd1234wxyz5678",
                    "base_url": None,
                    "api_version": None,
                }
            )
            == 0
        )
