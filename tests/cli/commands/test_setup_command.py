"""Tests for the `mcp-coder setup` subcommand: parser, execute_setup, dispatch."""

from __future__ import annotations

import argparse
import json
import logging
import shlex
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.commands.setup import _update_command, execute_setup
from mcp_coder.cli.main import create_parser, main
from mcp_coder.install.project_setup import SetupError
from mcp_coder.install.setup_state import (
    IGNORE_RULE,
    RECORD_NOT_IGNORED,
    SetupCheckError,
    SetupCheckResult,
)
from mcp_coder.utils.mcp_verification import get_bin_dir
from mcp_coder.utils.setup_config import SetupConfig, SetupStep

_RUN_SETUP = "mcp_coder.cli.commands.setup.run_setup"
_CHECK_SETUP = "mcp_coder.cli.commands.setup.check_setup"
_LOAD_CONFIG = "mcp_coder.cli.commands.setup.load_setup_config"
_CONFIG = SetupConfig(
    steps=(SetupStep(argv=("npm", "ci"), builtin=None, name="deps", timeout=600),),
    source="mcp-coder.toml",
)


class TestSetupParser:
    """create_parser() registers `setup` and parses its flags."""

    def test_defaults(self) -> None:
        args = create_parser().parse_args(["setup"])
        assert args.command == "setup"
        assert args.project_dir is None
        assert args.refresh is False
        assert args.skip_overrides is False

    def test_flags_are_parsed(self) -> None:
        args = create_parser().parse_args(
            ["setup", "--project-dir", "X", "--refresh", "--skip-overrides"]
        )
        assert args.project_dir == "X"
        assert args.refresh is True
        assert args.skip_overrides is True


class TestExecuteSetup:
    """execute_setup resolves the project dir, runs setup, maps errors to 1."""

    def test_passes_resolved_dir_and_flags(self, tmp_path: Path) -> None:
        args = create_parser().parse_args(
            ["setup", "--project-dir", str(tmp_path), "--refresh", "--skip-overrides"]
        )
        with patch(_RUN_SETUP) as mock_run:
            assert execute_setup(args) == 0
        mock_run.assert_called_once_with(
            tmp_path.resolve(), refresh=True, skip_overrides=True
        )

    def test_success_returns_zero(self, tmp_path: Path) -> None:
        args = create_parser().parse_args(["setup", "--project-dir", str(tmp_path)])
        with patch(_RUN_SETUP) as mock_run:
            assert execute_setup(args) == 0
        mock_run.assert_called_once_with(
            tmp_path.resolve(), refresh=False, skip_overrides=False
        )

    def test_no_project_dir_uses_cwd(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        args = create_parser().parse_args(["setup"])
        with patch(_RUN_SETUP) as mock_run:
            assert execute_setup(args) == 0
        assert mock_run.call_args.args[0] == tmp_path.resolve()

    def test_value_error_returns_one_and_logs(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        args = create_parser().parse_args(["setup", "--project-dir", str(tmp_path)])
        with (
            patch(_RUN_SETUP, side_effect=ValueError("bad setup table")),
            caplog.at_level(logging.ERROR),
        ):
            assert execute_setup(args) == 1
        assert "bad setup table" in caplog.text

    def test_setup_error_returns_one_and_logs(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        args = create_parser().parse_args(["setup", "--project-dir", str(tmp_path)])
        with (
            patch(_RUN_SETUP, side_effect=SetupError("npm ci: exited with code 1")),
            caplog.at_level(logging.ERROR),
        ):
            assert execute_setup(args) == 1
        assert "npm ci: exited with code 1" in caplog.text

    def test_missing_project_dir_returns_one(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        missing = tmp_path / "does-not-exist"
        args = create_parser().parse_args(["setup", "--project-dir", str(missing)])
        mock_run = MagicMock()
        with patch(_RUN_SETUP, mock_run), caplog.at_level(logging.INFO):
            assert execute_setup(args) == 1
        mock_run.assert_not_called()
        assert str(missing.resolve()) in caplog.text
        assert "nothing to do" not in caplog.text

    def test_file_as_project_dir_returns_one(self, tmp_path: Path) -> None:
        a_file = tmp_path / "file.txt"
        a_file.write_text("x", encoding="utf-8")
        args = create_parser().parse_args(["setup", "--project-dir", str(a_file)])
        with patch(_RUN_SETUP) as mock_run:
            assert execute_setup(args) == 1
        mock_run.assert_not_called()


class TestSetupCheckParser:
    """`--check` is a flag, exclusive with `--refresh`."""

    def test_check_defaults_false(self) -> None:
        assert create_parser().parse_args(["setup"]).check is False

    def test_check_with_refresh_exits_two(self) -> None:
        with pytest.raises(SystemExit) as exc_info:
            create_parser().parse_args(["setup", "--check", "--refresh"])
        assert exc_info.value.code == 2

    def test_check_with_skip_overrides_accepted(self) -> None:
        args = create_parser().parse_args(["setup", "--check", "--skip-overrides"])
        assert args.check is True
        assert args.skip_overrides is True


def _check_args(project_dir: Path, *extra: str) -> argparse.Namespace:
    return create_parser().parse_args(
        ["setup", "--check", "--project-dir", str(project_dir), *extra]
    )


def _expected_exe(platform: str) -> Path:
    name = "mcp-coder.exe" if platform == "win32" else "mcp-coder"
    return get_bin_dir(Path(sys.prefix)) / name


class TestExecuteSetupCheck:
    """execute_setup with --check reports the setup state and runs no step."""

    def test_current_returns_zero_prints_nothing(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        with (
            patch(_LOAD_CONFIG, return_value=_CONFIG),
            patch(_CHECK_SETUP, return_value=SetupCheckResult("current")),
            patch(_RUN_SETUP) as mock_run,
        ):
            assert execute_setup(_check_args(tmp_path)) == 0
        mock_run.assert_not_called()
        assert capsys.readouterr().out == ""

    def test_no_record_returns_ten_with_command(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        with (
            patch(_LOAD_CONFIG, return_value=_CONFIG),
            patch(_CHECK_SETUP, return_value=SetupCheckResult("no_record")),
            patch(_RUN_SETUP) as mock_run,
        ):
            assert execute_setup(_check_args(tmp_path)) == 10
        mock_run.assert_not_called()
        lines = capsys.readouterr().out.splitlines()
        assert lines[0] == f"No setup record in {tmp_path.resolve()}."
        assert lines[1] == "Update it with:"
        assert str(_expected_exe(sys.platform)) in lines[2]
        assert "setup --project-dir" in lines[2]

    def test_no_record_not_ignored_names_rule_first(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        result = SetupCheckResult("no_record", RECORD_NOT_IGNORED)
        with (
            patch(_LOAD_CONFIG, return_value=_CONFIG),
            patch(_CHECK_SETUP, return_value=result),
        ):
            assert execute_setup(_check_args(tmp_path)) == 10
        project = tmp_path.resolve()
        lines = capsys.readouterr().out.splitlines()
        assert lines[0] == f"No setup record in {project} ({RECORD_NOT_IGNORED})."
        assert lines[1] == f"Add this line to {project / '.gitignore'}:"
        assert lines[2] == f"  {IGNORE_RULE}"
        assert lines[3] == "Then update it with:"
        assert "setup --project-dir" in lines[4]

    def test_outdated_prints_reason_and_output(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        result = SetupCheckResult(
            "outdated", "deps check failed", "missing: left-pad@1.0.0"
        )
        with (
            patch(_LOAD_CONFIG, return_value=_CONFIG),
            patch(_CHECK_SETUP, return_value=result),
        ):
            assert execute_setup(_check_args(tmp_path)) == 10
        lines = capsys.readouterr().out.splitlines()
        assert lines[0] == (
            f"Project setup is outdated in {tmp_path.resolve()} (deps check failed)."
        )
        assert lines[1] == "missing: left-pad@1.0.0"
        assert lines[2] == "Update it with:"
        assert lines[3].startswith("  ")

    def test_check_setup_receives_skip_overrides(self, tmp_path: Path) -> None:
        with (
            patch(_LOAD_CONFIG, return_value=_CONFIG) as mock_load,
            patch(_CHECK_SETUP, return_value=SetupCheckResult("current")) as mock_chk,
        ):
            execute_setup(_check_args(tmp_path, "--skip-overrides"))
            execute_setup(_check_args(tmp_path))
        mock_load.assert_called_with(tmp_path.resolve())
        assert mock_chk.call_args_list[0].args == (tmp_path.resolve(), _CONFIG)
        assert mock_chk.call_args_list[0].kwargs == {"skip_overrides": True}
        assert mock_chk.call_args_list[1].kwargs == {"skip_overrides": False}

    def test_command_includes_skip_overrides_only_when_given(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        with (
            patch(_LOAD_CONFIG, return_value=_CONFIG),
            patch(_CHECK_SETUP, return_value=SetupCheckResult("no_record")),
        ):
            execute_setup(_check_args(tmp_path, "--skip-overrides"))
            with_flag = capsys.readouterr().out.splitlines()[-1]
            execute_setup(_check_args(tmp_path))
            without_flag = capsys.readouterr().out.splitlines()[-1]
        assert with_flag.endswith(" --skip-overrides")
        assert "--skip-overrides" not in without_flag

    def test_invalid_config_returns_ten(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        with (
            patch(_LOAD_CONFIG, side_effect=ValueError("bad setup table")),
            patch(_CHECK_SETUP) as mock_chk,
            caplog.at_level(logging.ERROR),
        ):
            assert execute_setup(_check_args(tmp_path)) == 10
        mock_chk.assert_not_called()
        assert "bad setup table" in caplog.text

    def test_setup_check_error_returns_ten(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        error = SetupCheckError("deps: check 'npm' not found", timed_out=False)
        with (
            patch(_LOAD_CONFIG, return_value=_CONFIG),
            patch(_CHECK_SETUP, side_effect=error),
            caplog.at_level(logging.ERROR),
        ):
            assert execute_setup(_check_args(tmp_path)) == 10
        assert "deps: check 'npm' not found" in caplog.text

    def test_missing_project_dir_returns_ten(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        missing = tmp_path / "does-not-exist"
        with patch(_CHECK_SETUP) as mock_chk, caplog.at_level(logging.ERROR):
            assert execute_setup(_check_args(missing)) == 10
        mock_chk.assert_not_called()
        assert str(missing.resolve()) in caplog.text

    def test_missing_project_dir_without_check_still_one(self, tmp_path: Path) -> None:
        missing = tmp_path / "does-not-exist"
        args = create_parser().parse_args(["setup", "--project-dir", str(missing)])
        assert execute_setup(args) == 1


def _write_settings(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _guarded_settings(path: Path, key: str = "VIRTUAL_ENV") -> None:
    _write_settings(path, json.dumps({"env": {key: "C:/elsewhere"}}))


def _assert_names_project_settings(line: str, key: str) -> None:
    # tmp_path may sit under the home dir, shown as "~": match the path tail.
    assert ".claude" in line
    assert "settings.json" in line
    assert f"env.{key}" in line


class TestSetupCheckClaudeEnv:
    """--check also scans the Claude settings env: 11 overrides, 10 warnings."""

    def test_current_setup_guarded_key_returns_eleven(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _guarded_settings(tmp_path / ".claude" / "settings.json", "MCP_CODER_VENV_PATH")
        with (
            patch(_LOAD_CONFIG, return_value=_CONFIG),
            patch(_CHECK_SETUP, return_value=SetupCheckResult("current")),
        ):
            assert execute_setup(_check_args(tmp_path)) == 11
        out = capsys.readouterr().out
        assert "ERROR" in out
        _assert_names_project_settings(out, "MCP_CODER_VENV_PATH")

    def test_outdated_and_guarded_key_prints_error_last(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _guarded_settings(tmp_path / ".claude" / "settings.local.json")
        result = SetupCheckResult("outdated", "deps check failed")
        with (
            patch(_LOAD_CONFIG, return_value=_CONFIG),
            patch(_CHECK_SETUP, return_value=result),
        ):
            assert execute_setup(_check_args(tmp_path)) == 11
        lines = capsys.readouterr().out.splitlines()
        assert lines[0].startswith("Project setup is outdated")
        assert "settings.local.json" in lines[-1]
        assert "env.VIRTUAL_ENV" in lines[-1]

    def test_config_error_still_runs_env_check(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        _guarded_settings(tmp_path / ".claude" / "settings.json")
        with (
            patch(_LOAD_CONFIG, side_effect=ValueError("bad setup table")),
            caplog.at_level(logging.ERROR),
        ):
            assert execute_setup(_check_args(tmp_path)) == 11
        assert "bad setup table" in caplog.text
        _assert_names_project_settings(capsys.readouterr().out, "VIRTUAL_ENV")

    def test_missing_project_dir_scans_user_settings(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        config_dir = tmp_path / "config"
        _guarded_settings(config_dir / "settings.json", "MCP_CODER_PROJECT_DIR")
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config_dir))
        with patch(_CHECK_SETUP) as mock_chk:
            assert execute_setup(_check_args(tmp_path / "does-not-exist")) == 11
        mock_chk.assert_not_called()
        out = capsys.readouterr().out
        assert "config" in out
        assert "settings.json" in out
        assert "env.MCP_CODER_PROJECT_DIR" in out

    def test_malformed_settings_only_returns_ten(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _write_settings(tmp_path / ".claude" / "settings.json", "{not json")
        with (
            patch(_LOAD_CONFIG, return_value=_CONFIG),
            patch(_CHECK_SETUP, return_value=SetupCheckResult("current")),
        ):
            assert execute_setup(_check_args(tmp_path)) == 10
        out = capsys.readouterr().out
        assert "WARNING" in out
        assert "Cannot read Claude settings" in out
        assert "settings.json" in out


class TestUpdateCommand:
    """The printed command names this environment's mcp-coder, quoted."""

    def test_win32_uses_double_quotes(self, tmp_path: Path) -> None:
        project = tmp_path / "my repo"
        with patch.object(sys, "platform", "win32"):
            command = _update_command(project, skip_overrides=False)
            exe = _expected_exe("win32")
        assert command == f'"{exe}" setup --project-dir "{project}"'

    def test_linux_uses_shlex_quote(self, tmp_path: Path) -> None:
        project = tmp_path / "my repo"
        with patch.object(sys, "platform", "linux"):
            command = _update_command(project, skip_overrides=True)
            exe = _expected_exe("linux")
        assert command == (
            f"{shlex.quote(str(exe))} setup --project-dir "
            f"{shlex.quote(str(project))} --skip-overrides"
        )
        assert f"'{project}'" in command


class TestSetupDispatch:
    """main() routes the setup command to execute_setup."""

    def test_main_dispatches_setup(self) -> None:
        with (
            patch(
                "mcp_coder.cli.commands.setup.execute_setup", return_value=0
            ) as mock_execute,
            patch("sys.argv", ["mcp-coder", "setup", "--refresh"]),
        ):
            assert main() == 0
        mock_execute.assert_called_once()
        assert mock_execute.call_args.args[0].command == "setup"
