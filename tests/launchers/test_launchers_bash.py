"""Run ``claude.sh`` / ``claude_local.sh`` through bash with stub executables."""

import shutil
import sys
from pathlib import Path

import pytest

from mcp_coder.utils.subprocess_runner import CommandOptions, execute_subprocess

# On Windows the `bash` on PATH may be WSL's, which sees other paths.
pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("bash") is None,
    reason="runs the launchers through a POSIX bash",
)

REPO_ROOT = Path(__file__).resolve().parents[2]

LAUNCHERS = ["claude.sh", "claude_local.sh"]


def _write_exe(path: Path, body: str) -> None:
    """Write an executable bash script."""
    path.write_text(f"#!/usr/bin/env bash\n{body}\n", encoding="utf-8", newline="\n")
    path.chmod(0o755)


def _write_stubs(bin_dir: Path, setup_rc: int) -> None:
    """Create the ``mcp-coder`` and ``mcp-workspace`` stubs."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    _write_exe(bin_dir / "mcp-coder", f'[ "$1" = setup ] && exit {setup_rc}; exit 0')
    _write_exe(bin_dir / "mcp-workspace", "echo stub")


def _run(tmp_path: Path, launcher: str, setup_rc: int) -> tuple[int, str]:
    """Run the launcher from a project dir; return (exit code, stdout)."""
    proj = tmp_path / "proj"
    proj.mkdir()
    script = proj / launcher
    shutil.copyfile(REPO_ROOT / launcher, script)

    claude_stub = tmp_path / "claude"
    _write_exe(claude_stub, 'echo CLAUDE_STUB "$@"; echo "USERPROFILE=$USERPROFILE"')

    for name in (".mcp.macos.json", ".mcp.linux.json"):
        (proj / name).write_text("{}", encoding="utf-8")
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)

    env: dict[str, str] = {
        "TERM": "dumb",
        "CLAUDE_BIN": str(claude_stub),
        "HOME": str(home),
    }
    env_remove: list[str] = ["CLAUDE_CONFIG_DIR", "USERPROFILE"]
    if launcher == "claude.sh":
        # External tool env, no project .venv.
        tool = tmp_path / "tool"
        _write_stubs(tool / "bin", setup_rc)
        env["VIRTUAL_ENV"] = str(tool)
    else:
        venv = proj / ".venv"
        bin_dir = venv / "bin"
        _write_stubs(bin_dir, setup_rc)
        (bin_dir / "activate").write_text(
            f'export VIRTUAL_ENV="{venv}"\nexport PATH="$VIRTUAL_ENV/bin:$PATH"\n',
            encoding="utf-8",
            newline="\n",
        )
        env_remove.append("VIRTUAL_ENV")

    result = execute_subprocess(
        ["bash", str(script)],
        CommandOptions(
            cwd=str(proj),
            env=env,
            env_remove=env_remove,
            input_data="\n",
            timeout_seconds=60,
        ),
    )
    return result.return_code, result.stdout


@pytest.mark.parametrize("launcher", LAUNCHERS)
def test_setup_ok_starts_claude(tmp_path: Path, launcher: str) -> None:
    """Exit 0: Claude starts without a pause."""
    _, stdout = _run(tmp_path, launcher, 0)

    assert "CLAUDE_STUB" in stdout
    assert "Press Enter" not in stdout


@pytest.mark.parametrize("launcher", LAUNCHERS)
def test_setup_warnings_pause_then_start(tmp_path: Path, launcher: str) -> None:
    """Exit 10: the launcher pauses, then starts Claude."""
    _, stdout = _run(tmp_path, launcher, 10)

    assert "Press Enter to start Claude anyway" in stdout
    assert "CLAUDE_STUB" in stdout
    if launcher == "claude_local.sh":
        assert "tools/reinstall_local.sh" in stdout


@pytest.mark.parametrize("launcher", LAUNCHERS)
def test_settings_override_blocks_claude(tmp_path: Path, launcher: str) -> None:
    """Exit 11: Claude does not start and the launcher fails."""
    return_code, stdout = _run(tmp_path, launcher, 11)

    assert return_code != 0
    assert "CLAUDE_STUB" not in stdout


def test_unknown_code_fails_closed_in_claude_sh(tmp_path: Path) -> None:
    """Any other code: ``claude.sh`` refuses to start Claude."""
    return_code, stdout = _run(tmp_path, "claude.sh", 2)

    assert return_code != 0
    assert "setup check could not run (exit 2)" in stdout
    assert "CLAUDE_STUB" not in stdout


def test_unknown_code_pauses_in_claude_local_sh(tmp_path: Path) -> None:
    """Any other code: ``claude_local.sh`` warns, pauses, then starts Claude."""
    _, stdout = _run(tmp_path, "claude_local.sh", 2)

    assert "setup check could not run (exit 2)" in stdout
    assert "Press Enter" in stdout
    assert "CLAUDE_STUB" in stdout


@pytest.mark.parametrize("launcher", LAUNCHERS)
@pytest.mark.parametrize(
    ("user_config", "passed"),
    [('{"mcpServers": {}}', True), ("{}", False), (None, False)],
)
def test_user_config_passed_in_strict_mode(
    tmp_path: Path, launcher: str, user_config: str | None, passed: bool
) -> None:
    """The user config is a second MCP config only when it has ``mcpServers``."""
    config_file = tmp_path / "home" / ".claude.json"
    config_file.parent.mkdir()
    if user_config is not None:
        config_file.write_text(user_config, encoding="utf-8")

    _, stdout = _run(tmp_path, launcher, 0)

    assert "--strict-mcp-config" in stdout
    assert (str(config_file) in stdout) is passed


@pytest.mark.parametrize("launcher", LAUNCHERS)
def test_userprofile_falls_back_to_home(tmp_path: Path, launcher: str) -> None:
    """``USERPROFILE``, used in ``.mcp.json``, is set to the home directory."""
    _, stdout = _run(tmp_path, launcher, 0)

    assert f"USERPROFILE={tmp_path / 'home'}" in stdout
