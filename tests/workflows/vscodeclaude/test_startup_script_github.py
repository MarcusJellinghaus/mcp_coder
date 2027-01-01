"""Test the install argv of a spec written by create_startup_script.

GitHub override semantics themselves (which packages, --refresh, no-deps,
etc.) live inside ``mcp_coder.install`` and are covered by ``tests/install/``
and the ``vscodeclaude-template-install`` CI job. Here we only
verify that a launched session keeps the overrides on:
``session_setup.build_install_argv`` does not pass ``--skip-overrides``.
"""

from pathlib import Path

import pytest

from mcp_coder.workflows.vscodeclaude.session_setup import build_install_argv
from mcp_coder.workflows.vscodeclaude.startup_script import create_startup_script
from mcp_coder.workflows.vscodeclaude.types import read_session_spec


def _write_mcp_config(tmp_path: Path, system: str) -> None:
    """Drop the mcp_config file POSIX create_startup_script requires."""
    name = ".mcp.linux.json" if system == "Linux" else ".mcp.macos.json"
    (tmp_path / name).write_text("{}", encoding="utf-8")


class TestInstallEnvDelegationWindows:
    """Windows-side spec + install-argv delegation contract."""

    def test_default_omits_skip_overrides(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mock_vscodeclaude_config: None,
    ) -> None:
        """Overrides stay on (no --skip-overrides)."""
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.startup_script.platform.system",
            lambda: "Windows",
        )

        create_startup_script(
            folder_path=tmp_path,
            issue_number=1,
            issue_title="Test",
            status="status-07:code-review",
            repo_name="test-repo",
            issue_url="https://github.com/test/repo/issues/1",
            is_intervention=False,
        )

        spec = read_session_spec(tmp_path)
        assert "--skip-overrides" not in build_install_argv(spec, tmp_path)


class TestInstallEnvDelegationPosix:
    """POSIX-side spec + install-argv delegation contract (parity with Windows)."""

    @pytest.mark.parametrize("system", ["Darwin", "Linux"])
    def test_default_omits_skip_overrides(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mock_vscodeclaude_config: None,
        system: str,
    ) -> None:
        """Overrides stay on (no --skip-overrides)."""
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.startup_script.platform.system",
            lambda: system,
        )
        _write_mcp_config(tmp_path, system)

        create_startup_script(
            folder_path=tmp_path,
            issue_number=1,
            issue_title="Test",
            status="status-07:code-review",
            repo_name="test-repo",
            issue_url="https://github.com/test/repo/issues/1",
            is_intervention=False,
        )

        spec = read_session_spec(tmp_path)
        assert "--skip-overrides" not in build_install_argv(spec, tmp_path)
