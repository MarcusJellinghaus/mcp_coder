"""Run ``claude.bat`` / ``claude_local.bat`` through cmd.exe with stub executables."""

import os
import re
import sys
from pathlib import Path

import pytest

from mcp_coder.utils.subprocess_runner import CommandOptions, execute_subprocess

pytestmark = pytest.mark.skipif(
    sys.platform != "win32", reason="runs the launchers through cmd.exe"
)

REPO_ROOT = Path(__file__).resolve().parents[2]

LAUNCHERS = ["claude.bat", "claude_local.bat"]


def _rewrite(text: str) -> str:
    """Point the launcher at ``.cmd`` stubs that a test can create."""
    for name in ("mcp-coder", "mcp-workspace", "mcp-tools-py"):
        text = text.replace(f'\\{name}.exe"', f'\\{name}.cmd"')
    # A .cmd invoked without `call` never returns; production runs .exe files.
    text = re.sub(r'(?m)^(?="!MCP_CODER_VENV_PATH!\\)', "call ", text)
    text = text.replace(
        r"C:\Users\%USERNAME%\.local\bin\claude.exe %*", "call claude.cmd %*"
    )
    return text


def _write_stubs(scripts: Path, setup_rc: int) -> None:
    """Create the ``mcp-coder``, ``mcp-workspace`` and ``claude`` stubs."""
    scripts.mkdir(parents=True, exist_ok=True)
    (scripts / "mcp-coder.cmd").write_text(
        f'@echo off\nif "%1"=="setup" exit /b {setup_rc}\nexit /b 0\n',
        newline="\r\n",
    )
    (scripts / "mcp-workspace.cmd").write_text(
        "@echo off\necho mcp-workspace stub\n", newline="\r\n"
    )
    (scripts / "claude.cmd").write_text("@echo off\necho CLAUDE_STUB\n", newline="\r\n")


def _run(tmp_path: Path, launcher: str, setup_rc: int) -> tuple[int, str]:
    """Run the rewritten launcher from a project dir; return (exit code, stdout)."""
    proj = tmp_path / "proj"
    proj.mkdir()
    bat = tmp_path / launcher
    bat.write_text(
        _rewrite((REPO_ROOT / launcher).read_text(encoding="utf-8")),
        encoding="utf-8",
        newline="\r\n",
    )

    env: dict[str, str] = {}
    env_remove: list[str] = []
    if launcher == "claude.bat":
        # External tool env, no project .venv.
        tool = tmp_path / "tool"
        _write_stubs(tool / "Scripts", setup_rc)
        env["VIRTUAL_ENV"] = str(tool)
    else:
        venv = proj / ".venv"
        scripts = venv / "Scripts"
        _write_stubs(scripts, setup_rc)
        (scripts / "activate.bat").write_text(
            f'@echo off\nset "VIRTUAL_ENV={venv}"\nset "PATH={scripts};%PATH%"\n',
            newline="\r\n",
        )
        env_remove.append("VIRTUAL_ENV")

    result = execute_subprocess(
        [os.environ["COMSPEC"], "/c", str(bat)],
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
    if launcher == "claude_local.bat":
        assert r"tools\reinstall_local.bat" in stdout


@pytest.mark.parametrize("launcher", LAUNCHERS)
def test_settings_override_blocks_claude(tmp_path: Path, launcher: str) -> None:
    """Exit 11: Claude does not start and the launcher fails."""
    return_code, stdout = _run(tmp_path, launcher, 11)

    assert return_code != 0
    assert "CLAUDE_STUB" not in stdout


@pytest.mark.parametrize("setup_rc", [2, -1])
def test_unknown_code_fails_closed_in_claude_bat(tmp_path: Path, setup_rc: int) -> None:
    """Any other code: ``claude.bat`` refuses to start Claude."""
    return_code, stdout = _run(tmp_path, "claude.bat", setup_rc)

    assert return_code != 0
    assert f"setup check could not run (exit {setup_rc})" in stdout
    assert "CLAUDE_STUB" not in stdout


@pytest.mark.parametrize("setup_rc", [2, -1])
def test_unknown_code_pauses_in_claude_local_bat(tmp_path: Path, setup_rc: int) -> None:
    """Any other code: ``claude_local.bat`` warns, pauses, then starts Claude."""
    _, stdout = _run(tmp_path, "claude_local.bat", setup_rc)

    assert f"setup check could not run (exit {setup_rc})" in stdout
    assert "Press Enter" in stdout
    assert "CLAUDE_STUB" in stdout
