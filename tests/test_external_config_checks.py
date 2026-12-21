"""Unit tests for tests/external_config_checks.py.

All external effects (env, config, package lookup, venv and repo paths,
executable finders, CLI calls) are patched, so the fail path of every branch
runs in the unit suite.
"""

import importlib.util
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

import tests.external_config_checks as checks
from mcp_coder.llm.types import LLMAuthError
from mcp_coder.utils.subprocess_runner import CalledProcessError, TimeoutExpired

_KEY_VARS = ("OPENAI_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY")


def _set_config(monkeypatch: pytest.MonkeyPatch, cfg: dict[str, str | None]) -> None:
    monkeypatch.setattr(checks, "_load_langchain_config", lambda: cfg)


def _all_installed(monkeypatch: pytest.MonkeyPatch, *, except_: str = "") -> None:
    monkeypatch.setattr(checks, "_installed", lambda name: name != except_)


@pytest.fixture(autouse=True)
def _no_key_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in _KEY_VARS:
        monkeypatch.delenv(var, raising=False)


class TestInstalled:
    """_installed reports whether a package can be imported."""

    def test_installed_module(self) -> None:
        assert checks._installed("pytest") is True

    def test_unknown_module(self) -> None:
        assert checks._installed("no_such_module_xyz_1948") is False

    def test_find_spec_value_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def _raise(name: str) -> None:
            raise ValueError(f"{name}.__spec__ is None")

        monkeypatch.setattr(importlib.util, "find_spec", _raise)
        assert checks._installed("pytest") is False


class TestMissingLangchainCredentials:
    """missing_langchain_credentials names each missing credential item."""

    def test_langchain_core_missing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _all_installed(monkeypatch, except_="langchain_core")
        assert checks.missing_langchain_credentials() == [
            "langchain-core not installed"
        ]

    def test_config_load_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _all_installed(monkeypatch)

        def _raise() -> dict[str, str | None]:
            raise RuntimeError("bad toml")

        monkeypatch.setattr(checks, "_load_langchain_config", _raise)
        assert checks.missing_langchain_credentials() == [
            "Could not load langchain config: bad toml"
        ]

    def test_backend_and_model_missing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _all_installed(monkeypatch)
        _set_config(monkeypatch, {"backend": None, "model": None, "api_key": None})
        assert checks.missing_langchain_credentials() == [
            "llm.langchain.backend not set in config.toml",
            "llm.langchain.model not set in config.toml",
        ]

    @pytest.mark.parametrize(
        ("backend", "env_var", "message"),
        [
            (
                "openai",
                "OPENAI_API_KEY",
                "No OpenAI credentials: set OPENAI_API_KEY or [llm.langchain] api_key",
            ),
            (
                "gemini",
                "GEMINI_API_KEY",
                "No Gemini credentials: set GEMINI_API_KEY or [llm.langchain] api_key",
            ),
            (
                "anthropic",
                "ANTHROPIC_API_KEY",
                "No Anthropic credentials: set ANTHROPIC_API_KEY "
                "or [llm.langchain] api_key",
            ),
        ],
    )
    def test_backend_credentials(
        self,
        monkeypatch: pytest.MonkeyPatch,
        backend: str,
        env_var: str,
        message: str,
    ) -> None:
        _all_installed(monkeypatch)
        _set_config(monkeypatch, {"backend": backend, "model": "m", "api_key": None})
        assert checks.missing_langchain_credentials() == [message]

        monkeypatch.setenv(env_var, "secret")
        assert checks.missing_langchain_credentials() == []

        monkeypatch.delenv(env_var)
        _set_config(
            monkeypatch, {"backend": backend, "model": "m", "api_key": "secret"}
        )
        assert checks.missing_langchain_credentials() == []

    def test_backend_without_key_requirement(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _all_installed(monkeypatch)
        _set_config(monkeypatch, {"backend": "ollama", "model": "m", "api_key": None})
        assert checks.missing_langchain_credentials() == []


class TestMissingLangchainConfig:
    """missing_langchain_config adds the agent-mode prerequisites."""

    @pytest.fixture
    def configured(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
        """Make every langchain prerequisite present; return the fake venv dir."""
        _all_installed(monkeypatch)
        _set_config(
            monkeypatch, {"backend": "openai", "model": "m", "api_key": "secret"}
        )
        venv_scripts = tmp_path / "venv" / "Scripts"
        venv_scripts.mkdir(parents=True)
        (venv_scripts / "mcp-workspace").write_text("", encoding="utf-8")
        monkeypatch.setattr(sys, "executable", str(venv_scripts / "python"))
        repo_dir = tmp_path / "repo"
        repo_dir.mkdir()
        (repo_dir / ".mcp.json").write_text("{}", encoding="utf-8")
        monkeypatch.setattr(checks, "REPO_DIR", repo_dir)
        cwd = tmp_path / "cwd"
        cwd.mkdir()
        monkeypatch.setattr(Path, "cwd", classmethod(lambda cls: cwd))
        return venv_scripts

    def test_everything_present(self, configured: Path) -> None:
        assert checks.missing_langchain_config() == []
        assert checks.find_mcp_workspace() == configured / "mcp-workspace"
        assert checks.find_mcp_config() == checks.REPO_DIR / ".mcp.json"

    @pytest.mark.parametrize("package", ["langchain_mcp_adapters", "mcp", "langgraph"])
    def test_package_missing(
        self, configured: Path, monkeypatch: pytest.MonkeyPatch, package: str
    ) -> None:
        _all_installed(monkeypatch, except_=package)
        assert checks.missing_langchain_config() == [f"{package} not installed"]

    def test_credentials_missing(
        self, configured: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _set_config(monkeypatch, {"backend": "openai", "model": "m", "api_key": None})
        assert checks.missing_langchain_config() == [
            "No OpenAI credentials: set OPENAI_API_KEY or [llm.langchain] api_key"
        ]

    def test_mcp_workspace_missing(self, configured: Path) -> None:
        (configured / "mcp-workspace").unlink()
        assert checks.find_mcp_workspace() is None
        assert checks.missing_langchain_config() == [
            "mcp-workspace not installed in venv"
        ]

    def test_mcp_workspace_exe(self, configured: Path) -> None:
        (configured / "mcp-workspace").unlink()
        (configured / "mcp-workspace.exe").write_text("", encoding="utf-8")
        assert checks.missing_langchain_config() == []

    def test_mcp_json_missing(self, configured: Path) -> None:
        (checks.REPO_DIR / ".mcp.json").unlink()
        assert checks.find_mcp_config() is None
        assert checks.missing_langchain_config() == ["No .mcp.json found"]

    def test_mcp_json_in_cwd(self, configured: Path) -> None:
        (checks.REPO_DIR / ".mcp.json").unlink()
        (Path.cwd() / ".mcp.json").write_text("{}", encoding="utf-8")
        assert checks.find_mcp_config() == Path.cwd() / ".mcp.json"
        assert checks.missing_langchain_config() == []


class TestMissingClaudeCliConfig:
    """missing_claude_cli_config names a missing install or login."""

    @pytest.fixture
    def ask(self, monkeypatch: pytest.MonkeyPatch) -> MagicMock:
        """Find a fake Claude executable; return the patched ``ask_claude_code_cli``."""
        monkeypatch.setattr(
            checks, "find_claude_executable", lambda **_: "/fake/claude"
        )
        mock = MagicMock(return_value={"text": "OK"})
        monkeypatch.setattr(checks, "ask_claude_code_cli", mock)
        return mock

    def test_not_installed(
        self, ask: MagicMock, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def _raise(**_: object) -> str:
            raise FileNotFoundError("Claude Code CLI not found")

        monkeypatch.setattr(checks, "find_claude_executable", _raise)
        missing = checks.missing_claude_cli_config()
        assert len(missing) == 1
        assert "not installed" in missing[0]
        ask.assert_not_called()

    def test_logged_in(self, ask: MagicMock) -> None:
        assert checks.missing_claude_cli_config() == []
        ask.assert_called_once()
        cwd = ask.call_args.kwargs["cwd"]
        assert cwd is not None
        assert Path(cwd).resolve() != Path.cwd().resolve()

    def test_not_logged_in(self, ask: MagicMock) -> None:
        ask.side_effect = LLMAuthError("Run `claude`, then `/login`. Not logged in")
        missing = checks.missing_claude_cli_config()
        assert len(missing) == 1
        assert "/login" in missing[0]

    def test_call_failed(self, ask: MagicMock) -> None:
        ask.side_effect = CalledProcessError(1, "claude", stderr="boom")
        missing = checks.missing_claude_cli_config()
        assert len(missing) == 1
        assert "boom" in missing[0]

    def test_call_failed_reports_stream_log(self, ask: MagicMock) -> None:
        """The stream log under the deleted temp cwd is quoted, not just named."""

        def _fail(question: str, **kwargs: str) -> None:
            log = Path(kwargs["cwd"]) / "logs" / "claude-sessions" / "s.ndjson"
            log.parent.mkdir(parents=True)
            log.write_text('{"result": "Invalid API key"}\n', encoding="utf-8")
            raise CalledProcessError(
                1, "claude", output="", stderr=f"CLI failed. Stream file: {log}"
            )

        ask.side_effect = _fail
        missing = checks.missing_claude_cli_config()
        assert len(missing) == 1
        assert "Invalid API key" in missing[0]

    def test_timed_out(self, ask: MagicMock) -> None:
        ask.side_effect = TimeoutExpired("claude", 60)
        missing = checks.missing_claude_cli_config()
        assert len(missing) == 1
        assert "timed out" in missing[0]


class TestMissingCopilotCliConfig:
    """missing_copilot_cli_config names a missing install or a failed call."""

    @pytest.fixture
    def ask(self, monkeypatch: pytest.MonkeyPatch) -> MagicMock:
        """Find a fake Copilot executable; return the patched ``ask_copilot_cli``."""
        monkeypatch.setattr(checks, "find_executable", lambda *_, **__: "/fake/copilot")
        mock = MagicMock(return_value={"text": "OK"})
        monkeypatch.setattr(checks, "ask_copilot_cli", mock)
        return mock

    def test_not_installed(
        self, ask: MagicMock, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def _raise(*_: object, **__: object) -> str:
            raise FileNotFoundError("Executable 'copilot' not found in PATH.")

        monkeypatch.setattr(checks, "find_executable", _raise)
        assert checks.missing_copilot_cli_config() == ["Copilot CLI not installed"]
        ask.assert_not_called()

    def test_logged_in(self, ask: MagicMock) -> None:
        assert checks.missing_copilot_cli_config() == []
        ask.assert_called_once()
        cwd = ask.call_args.kwargs["cwd"]
        assert cwd is not None
        assert Path(cwd).resolve() != Path.cwd().resolve()

    def test_call_failed(self, ask: MagicMock) -> None:
        ask.side_effect = CalledProcessError(1, "copilot", stderr="not authenticated")
        missing = checks.missing_copilot_cli_config()
        assert len(missing) == 1
        assert "not authenticated" in missing[0]

    def test_call_failed_reports_stdout(self, ask: MagicMock) -> None:
        """Stdout is quoted when stderr only points at the stream file."""
        ask.side_effect = CalledProcessError(
            1,
            "copilot",
            output='{"type": "error", "message": "No authentication found"}',
            stderr="Stream file: /tmp/gone/session.ndjson",
        )
        missing = checks.missing_copilot_cli_config()
        assert len(missing) == 1
        assert "No authentication found" in missing[0]

    def test_timed_out(self, ask: MagicMock) -> None:
        ask.side_effect = TimeoutExpired("copilot", 120)
        missing = checks.missing_copilot_cli_config()
        assert len(missing) == 1
        assert "timed out" in missing[0]


class TestMissingJenkinsConfig:
    """missing_jenkins_config reads env first, then the [jenkins] config."""

    _ENV = {
        "JENKINS_URL": "https://jenkins.example.com",
        "JENKINS_USER": "user",
        "JENKINS_TOKEN": "token",
        "JENKINS_TEST_JOB": "folder/job",
    }

    @pytest.fixture(autouse=True)
    def _no_jenkins_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        for var in self._ENV:
            monkeypatch.delenv(var, raising=False)

    @staticmethod
    def _patch_config(
        monkeypatch: pytest.MonkeyPatch, values: dict[str, str | None]
    ) -> MagicMock:
        def _get(
            keys: list[tuple[str, str, str | None]],
        ) -> dict[tuple[str, str], str | None]:
            return {(section, key): values.get(key) for section, key, _ in keys}

        mock = MagicMock(side_effect=_get)
        monkeypatch.setattr(checks, "get_config_values", mock)
        return mock

    def test_all_env_set(self, monkeypatch: pytest.MonkeyPatch) -> None:
        for var, value in self._ENV.items():
            monkeypatch.setenv(var, value)
        config = self._patch_config(monkeypatch, {})
        assert checks.missing_jenkins_config() == []
        config.assert_not_called()

    def test_config_provides_all(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._patch_config(
            monkeypatch,
            {
                "server_url": "https://jenkins.example.com",
                "username": "user",
                "api_token": "token",
                "test_job": "folder/job",
            },
        )
        assert checks.missing_jenkins_config() == []

    def test_nothing_configured(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._patch_config(monkeypatch, {})
        assert checks.missing_jenkins_config() == [
            "JENKINS_URL or [jenkins] server_url not set",
            "JENKINS_USER or [jenkins] username not set",
            "JENKINS_TOKEN or [jenkins] api_token not set",
            "JENKINS_TEST_JOB or [jenkins] test_job not set",
        ]

    def test_env_and_config_combined(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("JENKINS_URL", "https://jenkins.example.com")
        monkeypatch.setenv("JENKINS_TEST_JOB", "folder/job")
        config = self._patch_config(
            monkeypatch, {"username": "user", "api_token": "token"}
        )
        assert checks.missing_jenkins_config() == []
        config.assert_called_once_with(
            [("jenkins", "username", None), ("jenkins", "api_token", None)]
        )

    def test_jenkins_settings_values(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("JENKINS_URL", "https://jenkins.example.com")
        self._patch_config(monkeypatch, {"username": "user", "api_token": ""})
        assert checks.jenkins_settings() == {
            "server_url": "https://jenkins.example.com",
            "username": "user",
            "api_token": None,
            "test_job": None,
        }


class TestMissingLlmConfig:
    """missing_llm_config checks mlflow and the resolved provider's group."""

    _HELPERS = {
        "claude": "missing_claude_cli_config",
        "copilot": "missing_copilot_cli_config",
        "langchain": "missing_langchain_config",
    }

    @pytest.fixture
    def helpers(self, monkeypatch: pytest.MonkeyPatch) -> dict[str, MagicMock]:
        """Patch the three group helpers; return them keyed by provider."""
        mocks: dict[str, MagicMock] = {}
        for provider, name in self._HELPERS.items():
            mocks[provider] = MagicMock(return_value=[])
            monkeypatch.setattr(checks, name, mocks[provider])
        return mocks

    @staticmethod
    def _resolve(monkeypatch: pytest.MonkeyPatch, provider: str) -> MagicMock:
        mock = MagicMock(return_value=(provider, "default"))
        monkeypatch.setattr(checks, "resolve_llm_method", mock)
        return mock

    def test_mlflow_missing(
        self, helpers: dict[str, MagicMock], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _all_installed(monkeypatch, except_="mlflow")
        self._resolve(monkeypatch, "claude")
        helpers["claude"].return_value = ["Claude CLI not installed: x"]
        assert checks.missing_llm_config() == [
            "mlflow not installed",
            "claude (from default): Claude CLI not installed: x",
        ]

    def test_invalid_provider(
        self, helpers: dict[str, MagicMock], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _all_installed(monkeypatch)
        monkeypatch.setattr(
            checks,
            "resolve_llm_method",
            MagicMock(
                side_effect=ValueError(
                    "Invalid LLM provider 'x' from env MCP_CODER_LLM_PROVIDER."
                )
            ),
        )
        missing = checks.missing_llm_config()
        assert len(missing) == 1
        assert "Invalid LLM provider" in missing[0]
        for helper in helpers.values():
            helper.assert_not_called()

    @pytest.mark.parametrize("provider", ["claude", "copilot", "langchain"])
    def test_provider_dispatch(
        self,
        helpers: dict[str, MagicMock],
        monkeypatch: pytest.MonkeyPatch,
        provider: str,
    ) -> None:
        _all_installed(monkeypatch)
        resolve = self._resolve(monkeypatch, provider)
        assert checks.missing_llm_config() == []
        resolve.assert_called_once_with(None)
        for name, helper in helpers.items():
            if name == provider:
                helper.assert_called_once_with()
            else:
                helper.assert_not_called()

        helpers[provider].return_value = ["item a", "item b"]
        assert checks.missing_llm_config() == [
            f"{provider} (from default): item a",
            f"{provider} (from default): item b",
        ]
