"""Test POSIX launcher and MCP config flags of create_startup_script."""

import stat
import sys
from pathlib import Path

import pytest

from mcp_coder.workflows.vscodeclaude.session_setup import build_claude_argv
from mcp_coder.workflows.vscodeclaude.startup_script import create_startup_script
from mcp_coder.workflows.vscodeclaude.types import read_session_spec


def _seed_mcp_config(tmp_path: Path, system: str) -> None:
    """Write the platform-appropriate MCP config file into tmp_path."""
    filenames = {
        "Windows": ".mcp.json",
        "Darwin": ".mcp.macos.json",
        "Linux": ".mcp.linux.json",
    }
    (tmp_path / filenames[system]).write_text("{}", encoding="utf-8")


def _assert_extra_follows_platform_file(
    argv: list[str], platform_file: str, extra: str
) -> None:
    """The platform file comes first, then ``extra``, then strict mode."""
    index = argv.index("--mcp-config")
    assert argv[index + 1 : index + 4] == [platform_file, extra, "--strict-mcp-config"]


class TestCreateStartupScriptPOSIX:
    """POSIX-specific tests for launcher + spec generation (Darwin / Linux)."""

    @pytest.mark.parametrize("system", ["Darwin", "Linux"])
    def test_filename_is_sh(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mock_vscodeclaude_config: None,
        system: str,
    ) -> None:
        """POSIX produces .vscodeclaude_start.sh."""
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.startup_script.platform.system",
            lambda: system,
        )
        _seed_mcp_config(tmp_path, system)

        script_path = create_startup_script(
            folder_path=tmp_path,
            issue_number=123,
            issue_title="Test issue",
            status="status-07:code-review",
            repo_name="test-repo",
            issue_url="https://github.com/test/repo/issues/123",
            is_intervention=False,
        )

        assert script_path.name == ".vscodeclaude_start.sh"

    @pytest.mark.parametrize("system", ["Darwin", "Linux"])
    def test_shebang_is_bash(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mock_vscodeclaude_config: None,
        system: str,
    ) -> None:
        """First line of the POSIX launcher is the bash shebang."""
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.startup_script.platform.system",
            lambda: system,
        )
        _seed_mcp_config(tmp_path, system)

        script_path = create_startup_script(
            folder_path=tmp_path,
            issue_number=1,
            issue_title="Test",
            status="status-07:code-review",
            repo_name="test-repo",
            issue_url="https://github.com/test/repo/issues/1",
            is_intervention=False,
        )

        content = script_path.read_text(encoding="utf-8")
        assert content.splitlines()[0] == "#!/usr/bin/env bash"

    @pytest.mark.parametrize(
        "system,expected_mcp_config",
        [
            ("Darwin", ".mcp.macos.json"),
            ("Linux", ".mcp.linux.json"),
        ],
    )
    def test_spec_mcp_config_per_platform(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mock_vscodeclaude_config: None,
        system: str,
        expected_mcp_config: str,
    ) -> None:
        """The spec carries the platform-specific MCP config filename."""
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.startup_script.platform.system",
            lambda: system,
        )
        _seed_mcp_config(tmp_path, system)

        create_startup_script(
            folder_path=tmp_path,
            issue_number=123,
            issue_title="Test issue",
            status="status-01:created",
            repo_name="test-repo",
            issue_url="https://github.com/test/repo/issues/123",
            is_intervention=False,
        )

        assert read_session_spec(tmp_path).mcp_config == expected_mcp_config

    @pytest.mark.skipif(
        sys.platform == "win32",
        reason="Windows ignores chmod(0o755) for the executable bit on regular files",
    )
    @pytest.mark.parametrize("system", ["Darwin", "Linux"])
    def test_executable_bit_set(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mock_vscodeclaude_config: None,
        system: str,
    ) -> None:
        """Generated POSIX launcher has the user-executable bit set."""
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.startup_script.platform.system",
            lambda: system,
        )
        _seed_mcp_config(tmp_path, system)

        script_path = create_startup_script(
            folder_path=tmp_path,
            issue_number=1,
            issue_title="Test",
            status="status-07:code-review",
            repo_name="test-repo",
            issue_url="https://github.com/test/repo/issues/1",
            is_intervention=False,
        )

        assert script_path.stat().st_mode & stat.S_IXUSR

    def test_missing_mcp_config_raises_filenotfound_darwin(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mock_vscodeclaude_config: None,
    ) -> None:
        """Darwin without .mcp.macos.json raises FileNotFoundError naming the file."""
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.startup_script.platform.system",
            lambda: "Darwin",
        )
        # Deliberately do NOT create .mcp.macos.json

        with pytest.raises(FileNotFoundError, match=r"\.mcp\.macos\.json"):
            create_startup_script(
                folder_path=tmp_path,
                issue_number=1,
                issue_title="Test",
                status="status-07:code-review",
                repo_name="test-repo",
                issue_url="https://github.com/test/repo/issues/1",
                is_intervention=False,
            )

    @pytest.mark.parametrize("system", ["Darwin", "Linux"])
    def test_intervention_spec_posix(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mock_vscodeclaude_config: None,
        system: str,
    ) -> None:
        """Intervention mode on POSIX writes an .sh launcher and flags the spec."""
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.startup_script.platform.system",
            lambda: system,
        )
        _seed_mcp_config(tmp_path, system)

        script_path = create_startup_script(
            folder_path=tmp_path,
            issue_number=1,
            issue_title="Test",
            status="status-06:implementing",
            repo_name="test-repo",
            issue_url="https://github.com/test/repo/issues/1",
            is_intervention=True,
        )

        assert script_path.name == ".vscodeclaude_start.sh"
        assert read_session_spec(tmp_path).is_intervention is True


class TestMcpConfigFlagsFullMatrix:
    """Every generated ``claude`` launch must carry the MCP config flags.

    Without ``--mcp-config <file> --strict-mcp-config``, Claude falls back to
    default ``.mcp.json`` discovery, which is Windows-only (issue #965). The
    flags are now produced by ``build_claude_argv`` from the spec's
    ``mcp_config`` field, so the matrix asserts on that argv.
    """

    @pytest.mark.parametrize(
        "system,expected_mcp_config",
        [
            ("Windows", ".mcp.json"),
            ("Darwin", ".mcp.macos.json"),
            ("Linux", ".mcp.linux.json"),
        ],
    )
    def test_single_command_has_flags(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mock_vscodeclaude_config: None,
        system: str,
        expected_mcp_config: str,
    ) -> None:
        """Single-command spec yields a claude argv with the flag pair."""
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.startup_script.platform.system",
            lambda: system,
        )
        _seed_mcp_config(tmp_path, system)

        create_startup_script(
            folder_path=tmp_path,
            issue_number=123,
            issue_title="Test",
            status="status-07:code-review",
            repo_name="test-repo",
            issue_url="https://github.com/test/repo/issues/123",
            is_intervention=False,
        )

        spec = read_session_spec(tmp_path)
        argv = build_claude_argv(spec, prompt="/x 123")
        assert "--mcp-config" in argv
        assert expected_mcp_config in argv
        assert "--strict-mcp-config" in argv
        _assert_extra_follows_platform_file(
            build_claude_argv(
                spec, prompt="/x 123", extra_mcp_config=str(tmp_path / "extra.json")
            ),
            expected_mcp_config,
            str(tmp_path / "extra.json"),
        )

    @pytest.mark.parametrize(
        "system,expected_mcp_config",
        [
            ("Windows", ".mcp.json"),
            ("Darwin", ".mcp.macos.json"),
            ("Linux", ".mcp.linux.json"),
        ],
    )
    def test_intervention_has_flags(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mock_vscodeclaude_config: None,
        system: str,
        expected_mcp_config: str,
    ) -> None:
        """Intervention spec yields a bare claude argv with the flag pair."""
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.startup_script.platform.system",
            lambda: system,
        )
        _seed_mcp_config(tmp_path, system)

        create_startup_script(
            folder_path=tmp_path,
            issue_number=1,
            issue_title="Test",
            status="status-06:implementing",
            repo_name="test-repo",
            issue_url="https://github.com/test/repo/issues/1",
            is_intervention=True,
        )

        spec = read_session_spec(tmp_path)
        argv = build_claude_argv(spec)
        assert "--mcp-config" in argv
        assert expected_mcp_config in argv
        assert "--strict-mcp-config" in argv
        _assert_extra_follows_platform_file(
            build_claude_argv(spec, extra_mcp_config=str(tmp_path / "extra.json")),
            expected_mcp_config,
            str(tmp_path / "extra.json"),
        )
