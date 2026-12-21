"""Unit tests for tests/external_config_checks.py.

All external effects (env, config, package lookup, venv and repo paths) are
patched, so the fail path of every offline branch runs in the unit suite.
"""

import importlib.util
import sys
from pathlib import Path

import pytest

import tests.external_config_checks as checks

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
    """_missing_langchain_credentials names each missing credential item."""

    def test_langchain_core_missing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _all_installed(monkeypatch, except_="langchain_core")
        assert checks._missing_langchain_credentials() == [
            "langchain-core not installed"
        ]

    def test_config_load_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _all_installed(monkeypatch)

        def _raise() -> dict[str, str | None]:
            raise RuntimeError("bad toml")

        monkeypatch.setattr(checks, "_load_langchain_config", _raise)
        assert checks._missing_langchain_credentials() == [
            "Could not load langchain config: bad toml"
        ]

    def test_backend_and_model_missing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _all_installed(monkeypatch)
        _set_config(monkeypatch, {"backend": None, "model": None, "api_key": None})
        assert checks._missing_langchain_credentials() == [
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
        assert checks._missing_langchain_credentials() == [message]

        monkeypatch.setenv(env_var, "secret")
        assert checks._missing_langchain_credentials() == []

        monkeypatch.delenv(env_var)
        _set_config(
            monkeypatch, {"backend": backend, "model": "m", "api_key": "secret"}
        )
        assert checks._missing_langchain_credentials() == []

    def test_backend_without_key_requirement(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _all_installed(monkeypatch)
        _set_config(monkeypatch, {"backend": "ollama", "model": "m", "api_key": None})
        assert checks._missing_langchain_credentials() == []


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
        assert checks.missing_langchain_config() == [
            "mcp-workspace not installed in venv"
        ]

    def test_mcp_workspace_exe(self, configured: Path) -> None:
        (configured / "mcp-workspace").unlink()
        (configured / "mcp-workspace.exe").write_text("", encoding="utf-8")
        assert checks.missing_langchain_config() == []

    def test_mcp_json_missing(self, configured: Path) -> None:
        (checks.REPO_DIR / ".mcp.json").unlink()
        assert checks.missing_langchain_config() == ["No .mcp.json found"]

    def test_mcp_json_in_cwd(self, configured: Path) -> None:
        (checks.REPO_DIR / ".mcp.json").unlink()
        (Path.cwd() / ".mcp.json").write_text("{}", encoding="utf-8")
        assert checks.missing_langchain_config() == []
