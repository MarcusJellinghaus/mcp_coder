"""Tests for icoder/env_setup.py — RuntimeInfo + environment setup."""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from mcp_coder.icoder.env_setup import (
    RuntimeInfo,
    _get_package_version,
    _probe_exposed_mcp_tools,
    setup_icoder_environment,
)
from mcp_coder.llm.claude_settings import ClaudeSettingsEnvError
from mcp_coder.utils.mcp_verification import ClaudeMCPStatus, MCPServerInfo


def test_get_package_version_known() -> None:
    """Real installed package returns a non-empty, non-"unknown" version."""
    result = _get_package_version("mcp-coder")
    assert result != "unknown"
    assert result  # non-empty


def test_get_package_version_missing_returns_unknown() -> None:
    """Non-existent package falls back to "unknown"."""
    assert _get_package_version("definitely-not-a-real-pkg-xyz-926") == "unknown"


@pytest.fixture()
def _clear_mcp_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove all MCP_CODER_* env vars for test isolation."""
    for key in ("MCP_CODER_VENV_PATH", "MCP_CODER_VENV_DIR", "MCP_CODER_PROJECT_DIR"):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture()
def fake_venv(tmp_path: Path) -> Path:
    """Create a fake venv with bin/Scripts dir and fake MCP binaries."""
    venv_root = tmp_path / "tool_env"
    subdir = "Scripts" if sys.platform == "win32" else "bin"
    bin_dir = venv_root / subdir
    bin_dir.mkdir(parents=True)
    # Create fake MCP server binaries
    ext = ".exe" if sys.platform == "win32" else ""
    for name in ("mcp-tools-py", "mcp-workspace"):
        (bin_dir / f"{name}{ext}").touch()
    return venv_root


_FAKE_MCP_SERVERS = [
    MCPServerInfo(name="mcp-tools-py", path=Path("/fake/mcp-tools-py"), version="1.0"),
    MCPServerInfo(
        name="mcp-workspace", path=Path("/fake/mcp-workspace"), version="2.0"
    ),
]


@pytest.fixture()
def _mock_externals(
    monkeypatch: pytest.MonkeyPatch,
    fake_venv: Path,
) -> None:
    """Mock prepare_llm_environment, verify_mcp_servers, metadata.version, and claude."""
    subdir = "Scripts" if sys.platform == "win32" else "bin"
    bin_dir = fake_venv / subdir
    monkeypatch.setattr(
        "mcp_coder.icoder.env_setup.prepare_llm_environment",
        lambda project_dir: {
            "MCP_CODER_VENV_PATH": str(bin_dir),
            "MCP_CODER_VENV_DIR": str(fake_venv),
            "MCP_CODER_PROJECT_DIR": str(project_dir),
        },
    )
    monkeypatch.setattr(
        "mcp_coder.icoder.env_setup.verify_mcp_servers",
        lambda _root: _FAKE_MCP_SERVERS,
    )
    monkeypatch.setattr(
        "mcp_coder.icoder.env_setup.importlib.metadata.version",
        lambda _pkg: "0.42.0",
    )
    monkeypatch.setattr(
        "mcp_coder.icoder.env_setup._get_claude_code_version",
        lambda: "1.2.3",
    )
    monkeypatch.setattr(
        "mcp_coder.icoder.env_setup.parse_claude_mcp_list",
        lambda *_a, **_kw: [
            ClaudeMCPStatus(name="mcp-tools-py", status_text="Connected", ok=True),
            ClaudeMCPStatus(name="mcp-workspace", status_text="Connected", ok=True),
        ],
    )
    # Default probe response: connected init exposing 3 mcp__* tools. Prevents
    # the claude-default tests from launching a real LLM subprocess.
    #
    # Build the response through the REAL ResponseAssembler fed a `system`
    # event, rather than hand-faking the {"raw_response": {"system": ...}}
    # shape. This exercises the actual assembler wiring that the blocking path
    # depends on, so a regression that dropped raw_response["system"] would make
    # the probe see 0 tools and fail test_claude_probe_connected_counts_tools.
    from mcp_coder.llm.types import ResponseAssembler

    def _fake_prompt_llm(*_a: object, **_kw: object) -> dict[str, object]:
        assembler = ResponseAssembler(provider="claude")
        assembler.add(
            {
                "type": "system",
                "data": {
                    "type": "system",
                    "subtype": "init",
                    "tools": [
                        "mcp__srv__tool_a",
                        "mcp__srv__tool_b",
                        "mcp__srv__tool_c",
                        "Bash",
                    ],
                    "mcp_servers": [{"name": "srv", "status": "connected"}],
                },
            }
        )
        assembler.add({"type": "text_delta", "text": "OK"})
        assembler.add({"type": "done", "session_id": "s1", "usage": {}})
        return dict(assembler.result())

    monkeypatch.setattr("mcp_coder.icoder.env_setup.prompt_llm", _fake_prompt_llm)


def _make_prompt_llm_with_servers(
    mcp_servers: list[dict[str, str]],
) -> Callable[..., dict[str, object]]:
    """Build a fake prompt_llm whose init event reports the given MCP servers."""
    from mcp_coder.llm.types import ResponseAssembler

    def _fake_prompt_llm(*_a: object, **_kw: object) -> dict[str, object]:
        assembler = ResponseAssembler(provider="claude")
        assembler.add(
            {
                "type": "system",
                "data": {
                    "type": "system",
                    "subtype": "init",
                    "tools": ["mcp__srv__tool_a"],
                    "mcp_servers": mcp_servers,
                },
            }
        )
        assembler.add({"type": "text_delta", "text": "OK"})
        assembler.add({"type": "done", "session_id": "s1", "usage": {}})
        return dict(assembler.result())

    return _fake_prompt_llm


@pytest.mark.usefixtures("_clear_mcp_env", "_mock_externals")
class TestSetupIcoderEnvironment:
    """Tests for setup_icoder_environment()."""

    def test_setup_returns_runtime_info(self, tmp_path: Path) -> None:
        """Verify all RuntimeInfo fields are populated."""
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        (project_dir / ".venv").mkdir()

        info = setup_icoder_environment(project_dir)

        assert isinstance(info, RuntimeInfo)
        assert info.mcp_coder_version == "0.42.0"
        assert info.mcp_coder_utils_version == "0.42.0"
        assert (
            info.python_version
            == f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
        )
        assert info.claude_code_version == "1.2.3"
        assert info.project_dir == str(project_dir)
        assert info.mcp_servers == _FAKE_MCP_SERVERS
        assert "MCP_CODER_VENV_PATH" in info.env_vars
        assert "MCP_CODER_VENV_DIR" in info.env_vars
        assert "MCP_CODER_PROJECT_DIR" in info.env_vars

    def test_tool_env_uses_detected_venv(self, tmp_path: Path, fake_venv: Path) -> None:
        """tool_env_path should equal the detected venv from prepare_llm_environment."""
        project_dir = tmp_path / "project"
        project_dir.mkdir()

        info = setup_icoder_environment(project_dir)

        assert info.tool_env_path == str(fake_venv)

    def test_project_venv_found(self, tmp_path: Path) -> None:
        """When project_dir/.venv exists, project_venv_path points to it."""
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        venv_dir = project_dir / ".venv"
        venv_dir.mkdir()

        info = setup_icoder_environment(project_dir)

        assert info.project_venv_path == str(venv_dir)

    def test_project_venv_fallback(
        self, tmp_path: Path, fake_venv: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """No .venv → fallback to sys.prefix with INFO log."""
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        # No .venv created

        with caplog.at_level(logging.INFO, logger="mcp_coder.icoder.env_setup"):
            info = setup_icoder_environment(project_dir)

        assert info.project_venv_path == str(fake_venv)
        assert any("No project .venv found" in msg for msg in caplog.messages)

    def test_env_vars_always_contain_all_three_keys(self, tmp_path: Path) -> None:
        """With no pre-set vars, all three MCP_CODER_* keys present."""
        project_dir = tmp_path / "project"
        project_dir.mkdir()

        info = setup_icoder_environment(project_dir)

        expected_keys = {
            "MCP_CODER_VENV_PATH",
            "MCP_CODER_VENV_DIR",
            "MCP_CODER_PROJECT_DIR",
        }
        assert expected_keys == set(info.env_vars.keys())

    def test_mcp_servers_verified(self, tmp_path: Path) -> None:
        """mcp_servers in RuntimeInfo comes from verify_mcp_servers."""
        project_dir = tmp_path / "project"
        project_dir.mkdir()

        info = setup_icoder_environment(project_dir)

        assert info.mcp_servers == _FAKE_MCP_SERVERS
        assert len(info.mcp_servers) == 2

    def test_mcp_connection_status_populated(self, tmp_path: Path) -> None:
        """mcp_connection_status is populated from parse_claude_mcp_list."""
        project_dir = tmp_path / "project"
        project_dir.mkdir()

        info = setup_icoder_environment(project_dir)

        assert info.mcp_connection_status is not None
        assert len(info.mcp_connection_status) == 2
        assert info.mcp_connection_status[0].name == "mcp-tools-py"
        assert info.mcp_connection_status[0].ok is True

    def test_mcp_connection_status_none_on_failure(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """mcp_connection_status is None when parse_claude_mcp_list returns None."""
        monkeypatch.setattr(
            "mcp_coder.icoder.env_setup.parse_claude_mcp_list",
            lambda *_a, **_kw: None,
        )
        project_dir = tmp_path / "project"
        project_dir.mkdir()

        info = setup_icoder_environment(project_dir)

        assert info.mcp_connection_status is None


@pytest.mark.usefixtures("_clear_mcp_env", "_mock_externals")
class TestProbeExposedMcpTools:
    """Tests for the guarded MCP-tool probe wired into setup_icoder_environment."""

    def test_langchain_provider_skips_probe(self, tmp_path: Path) -> None:
        """provider != 'claude' leaves the two probe fields None (probe not run)."""
        project_dir = tmp_path / "project"
        project_dir.mkdir()

        info = setup_icoder_environment(project_dir, provider="langchain")

        assert info.mcp_tools_exposed is None
        assert info.mcp_tools_status is None

    def test_claude_probe_connected_counts_tools(self, tmp_path: Path) -> None:
        """Claude probe with a connected init and 3 mcp__* tools → count/status."""
        project_dir = tmp_path / "project"
        project_dir.mkdir()

        info = setup_icoder_environment(project_dir, provider="claude")

        assert info.mcp_tools_exposed == 3
        assert info.mcp_tools_status == "connected"

    def test_probe_exception_yields_none(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A raising prompt_llm is swallowed → fields None, no exception propagates."""

        def _raise(*_a: object, **_kw: object) -> object:
            raise RuntimeError("boom")

        monkeypatch.setattr("mcp_coder.icoder.env_setup.prompt_llm", _raise)
        project_dir = tmp_path / "project"
        project_dir.mkdir()

        info = setup_icoder_environment(project_dir, provider="claude")

        assert info.mcp_tools_exposed is None
        assert info.mcp_tools_status is None

    def test_needs_auth_only_stays_connected(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Only non-connected servers are needs-auth → status 'connected'."""
        monkeypatch.setattr(
            "mcp_coder.icoder.env_setup.prompt_llm",
            _make_prompt_llm_with_servers(
                [
                    {"name": "srv", "status": "connected"},
                    {"name": "claude.ai Google Drive", "status": "needs-auth"},
                ]
            ),
        )
        project_dir = tmp_path / "project"
        project_dir.mkdir()

        info = setup_icoder_environment(project_dir, provider="claude")

        assert info.mcp_tools_status == "connected"

    def test_needs_auth_plus_pending_is_pending(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """needs-auth + one pending server → status 'pending'."""
        monkeypatch.setattr(
            "mcp_coder.icoder.env_setup.prompt_llm",
            _make_prompt_llm_with_servers(
                [
                    {"name": "srv", "status": "pending"},
                    {"name": "claude.ai Google Drive", "status": "needs-auth"},
                ]
            ),
        )
        project_dir = tmp_path / "project"
        project_dir.mkdir()

        info = setup_icoder_environment(project_dir, provider="claude")

        assert info.mcp_tools_status == "pending"

    def test_needs_auth_plus_failed_is_fatal(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """needs-auth + one failed server → status 'fatal'."""
        monkeypatch.setattr(
            "mcp_coder.icoder.env_setup.prompt_llm",
            _make_prompt_llm_with_servers(
                [
                    {"name": "srv", "status": "failed"},
                    {"name": "claude.ai Google Drive", "status": "needs-auth"},
                ]
            ),
        )
        project_dir = tmp_path / "project"
        project_dir.mkdir()

        info = setup_icoder_environment(project_dir, provider="claude")

        assert info.mcp_tools_status == "fatal"

    def test_needs_auth_connectors_logged_at_info(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """needs-auth connectors are listed in an INFO log message."""
        monkeypatch.setattr(
            "mcp_coder.icoder.env_setup.prompt_llm",
            _make_prompt_llm_with_servers(
                [
                    {"name": "srv", "status": "connected"},
                    {"name": "claude.ai Google Drive", "status": "needs-auth"},
                    {"name": "claude.ai Gmail", "status": "needs-auth"},
                ]
            ),
        )
        project_dir = tmp_path / "project"
        project_dir.mkdir()

        with caplog.at_level(logging.INFO, logger="mcp_coder.icoder.env_setup"):
            info = setup_icoder_environment(project_dir, provider="claude")

        assert info.mcp_tools_status == "connected"
        assert any(
            "claude.ai Google Drive" in msg and "claude.ai Gmail" in msg
            for msg in caplog.messages
        )

    def test_probe_helper_langchain_returns_none_pair(self) -> None:
        """Direct call: non-claude provider returns (None, None) without prompting."""
        assert _probe_exposed_mcp_tools("langchain", None, {}, "/some/dir") == (
            None,
            None,
        )


def _write_guarded_settings(path: Path) -> None:
    """Write a Claude settings file whose ``env`` sets a guarded variable."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"env": {"VIRTUAL_ENV": "/elsewhere"}}', encoding="utf-8")


@pytest.mark.usefixtures("_clear_mcp_env", "_mock_externals")
class TestClaudeSettingsEnvCheck:
    """setup_icoder_environment refuses Claude settings overriding launcher vars."""

    def test_claude_project_settings_override_raises(self, tmp_path: Path) -> None:
        """Guarded key in <project>/.claude/settings.json → ClaudeSettingsEnvError."""
        project_dir = tmp_path / "project"
        _write_guarded_settings(project_dir / ".claude" / "settings.json")

        with pytest.raises(ClaudeSettingsEnvError, match="VIRTUAL_ENV"):
            setup_icoder_environment(project_dir, provider="claude")

    def test_claude_settings_file_override_raises(self, tmp_path: Path) -> None:
        """Guarded key only in the passed --settings file → ClaudeSettingsEnvError."""
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        settings = tmp_path / "custom_settings.json"
        _write_guarded_settings(settings)

        with pytest.raises(ClaudeSettingsEnvError, match="VIRTUAL_ENV"):
            setup_icoder_environment(
                project_dir, provider="claude", settings_file=str(settings)
            )

    def test_langchain_provider_ignores_claude_settings(self, tmp_path: Path) -> None:
        """Langchain never reads Claude settings → no raise, RuntimeInfo returned."""
        project_dir = tmp_path / "project"
        _write_guarded_settings(project_dir / ".claude" / "settings.json")
        settings = tmp_path / "custom_settings.json"
        _write_guarded_settings(settings)

        info = setup_icoder_environment(
            project_dir, provider="langchain", settings_file=str(settings)
        )

        assert isinstance(info, RuntimeInfo)


class TestRuntimeInfoDefaults:
    """Tests for RuntimeInfo default field values."""

    def test_mcp_connection_status_default_none(self) -> None:
        """RuntimeInfo without mcp_connection_status defaults to None."""
        info = RuntimeInfo(
            mcp_coder_version="1.0",
            mcp_coder_utils_version="1.0",
            python_version="3.12.0",
            claude_code_version="1.0",
            tool_env_path="/fake",
            project_venv_path="/fake",
            project_dir="/fake",
            env_vars={},
            mcp_servers=[],
        )
        assert info.mcp_connection_status is None

    def test_mcp_tools_fields_default_none(self) -> None:
        """RuntimeInfo without the probe fields defaults them to None."""
        info = RuntimeInfo(
            mcp_coder_version="1.0",
            mcp_coder_utils_version="1.0",
            python_version="3.12.0",
            claude_code_version="1.0",
            tool_env_path="/fake",
            project_venv_path="/fake",
            project_dir="/fake",
            env_vars={},
            mcp_servers=[],
        )
        assert info.mcp_tools_exposed is None
        assert info.mcp_tools_status is None
