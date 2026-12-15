"""Tests for the CLI run pipeline."""

import argparse
import logging
import os
import re
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.main import main
from mcp_coder.cli.pipeline import _detailed_log_file, _resolve_log_level, run_command
from mcp_coder.cli.registry import ENTRIES
from mcp_coder.utils.log_utils import OUTPUT

_PIPELINE_LOGGER = "mcp_coder.cli.pipeline"


def _args(command: str | None, **extra: object) -> argparse.Namespace:
    """Build a parsed-args namespace as the parser would for *command*."""
    return argparse.Namespace(command=command, help=False, log_level=None, **extra)


@pytest.fixture(name="quiet_setup")
def fixture_quiet_setup() -> Iterator[MagicMock]:
    """Patch logging setup, truststore and the traffic log out of run_command."""
    with (
        patch("mcp_coder.cli.pipeline.setup_logging") as setup_logging,
        patch("mcp_coder.utils.ssl_setup.ensure_truststore"),
        patch("mcp_coder.mcp_workspace_github.set_traffic_log_context"),
    ):
        yield setup_logging


class TestResolveLogLevel:
    """Tests for _resolve_log_level."""

    def test_coordinator_defaults_info(self) -> None:
        """The coordinator entry defaults to INFO."""
        args = _args("coordinator")
        assert _resolve_log_level(ENTRIES["coordinator"], args) == "INFO"

    @pytest.mark.parametrize(
        "name",
        [
            "help",
            "verify",
            "check",
            "gh-tool",
            "git-tool",
            "commit",
            "init",
            "prompt",
            "create-plan",
            "implement",
            "create-pr",
            "vscodeclaude",
            "vscodeclaude launch",
            "vscodeclaude status",
        ],
    )
    def test_other_entries_default_output(self, name: str) -> None:
        """Every other entry defaults to OUTPUT."""
        assert _resolve_log_level(ENTRIES[name], _args(name)) == "OUTPUT"

    def test_explicit_overrides_default(self) -> None:
        """An explicit --log-level always wins."""
        args = argparse.Namespace(command="help", log_level="DEBUG")
        assert _resolve_log_level(ENTRIES["help"], args) == "DEBUG"

        args = argparse.Namespace(command="coordinator", log_level="WARNING")
        assert _resolve_log_level(ENTRIES["coordinator"], args) == "WARNING"


class TestDetailedLogFile:
    """Tests for the detailed INFO log file of Jenkins executor runs."""

    def test_path_in_executor_build(self, tmp_path: Path) -> None:
        """BUILD_URL and an existing project dir give a file under <project>/logs."""
        env = {
            "BUILD_URL": "http://jenkins/job/1/",
            "MCP_CODER_PROJECT_DIR": str(tmp_path),
        }
        with patch.dict(os.environ, env):
            result = _detailed_log_file("gh-tool-set-status")

        assert result is not None
        path = Path(result)
        assert path.parent == tmp_path / "logs"
        pattern = (
            rf"^mcp_coder_gh-tool-set-status_\d{{8}}T\d{{6}}Z_{os.getpid()}\.jsonl$"
        )
        assert re.match(pattern, path.name)

    def test_no_project_dir_returns_none(self) -> None:
        """A build without MCP_CODER_PROJECT_DIR (the coordinator) writes no file."""
        with patch.dict(os.environ, {"BUILD_URL": "http://jenkins/job/1/"}):
            os.environ.pop("MCP_CODER_PROJECT_DIR", None)
            assert _detailed_log_file("coordinator") is None

    def test_missing_project_dir_returns_none(self, tmp_path: Path) -> None:
        """A stale MCP_CODER_PROJECT_DIR gives no file and creates no directory."""
        missing = tmp_path / "gone"
        env = {
            "BUILD_URL": "http://jenkins/job/1/",
            "MCP_CODER_PROJECT_DIR": str(missing),
        }
        with patch.dict(os.environ, env):
            assert _detailed_log_file("implement") is None
        assert not missing.exists()

    def test_no_command_returns_none(self, tmp_path: Path) -> None:
        """Without a command there is no file."""
        env = {
            "BUILD_URL": "http://jenkins/job/1/",
            "MCP_CODER_PROJECT_DIR": str(tmp_path),
        }
        with patch.dict(os.environ, env):
            assert _detailed_log_file(None) is None

    def test_no_build_url_returns_none(self, tmp_path: Path) -> None:
        """Outside Jenkins (no BUILD_URL) there is no file."""
        with patch.dict(os.environ, {"MCP_CODER_PROJECT_DIR": str(tmp_path)}):
            assert _detailed_log_file("implement") is None

    def test_main_sets_up_file_and_console(self, tmp_path: Path) -> None:
        """In an executor build main() logs INFO to the file and keeps --log-level."""
        env = {
            "BUILD_URL": "http://jenkins/job/1/",
            "MCP_CODER_PROJECT_DIR": str(tmp_path),
        }
        with (
            patch.dict(os.environ, env),
            patch("mcp_coder.cli.pipeline.setup_logging") as mock_setup_logging,
            patch("mcp_coder.cli.commands.verify.execute_verify", return_value=0),
            patch("mcp_coder.utils.ssl_setup.ensure_truststore"),
            patch("sys.argv", ["mcp-coder", "--log-level", "OUTPUT", "verify"]),
        ):
            rc = main()

        assert rc == 0
        mock_setup_logging.assert_called_once()
        args, kwargs = mock_setup_logging.call_args
        assert args[0] == "INFO"
        assert "mcp_coder_verify_" in args[1]
        assert kwargs == {"console_level": "OUTPUT"}


class TestGroupWithoutSubcommand:
    """A group without subcommand logs its error and the help hint, exit 1."""

    @pytest.mark.parametrize(
        ("group", "debug", "error"),
        [
            (
                "check",
                "Check subcommand required",
                "Please specify a check subcommand (e.g., 'branch-status', 'file-size')",
            ),
            (
                "gh-tool",
                "gh-tool subcommand required",
                "Please specify a gh-tool subcommand"
                " (e.g., 'get-base-branch', 'define-labels', 'issue-stats',"
                " 'set-status', 'merge-pr', 'checkout-issue-branch')",
            ),
            (
                "git-tool",
                "git-tool subcommand required",
                "Please specify a git-tool subcommand (e.g., 'compact-diff')",
            ),
            (
                "config",
                None,
                "Please specify a config subcommand (e.g., 'get')",
            ),
            (
                "vscodeclaude",
                "vscodeclaude subcommand required",
                "Please specify a subcommand (e.g., 'launch', 'status')",
            ),
        ],
    )
    def test_messages_and_exit_code(
        self,
        group: str,
        debug: str | None,
        error: str,
        quiet_setup: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """The exact DEBUG (if any), ERROR and OUTPUT hint lines, in order."""
        sub_attr = f"{group.replace('-', '_')}_subcommand"
        args = _args(group, **{sub_attr: None})

        with caplog.at_level(logging.DEBUG):
            rc = run_command(ENTRIES[group], args)

        assert rc == 1
        quiet_setup.assert_called_once_with("OUTPUT")
        records = [
            (r.levelno, r.getMessage())
            for r in caplog.records
            if r.name == _PIPELINE_LOGGER and not r.getMessage().startswith("Starting")
        ]
        expected = [] if debug is None else [(logging.DEBUG, debug)]
        expected += [
            (logging.ERROR, error),
            (OUTPUT, f"Try 'mcp-coder {group} --help' for more information."),
        ]
        assert records == expected


class TestBoundary:
    """The CLI error boundary around the handler."""

    @pytest.mark.usefixtures("quiet_setup")
    def test_keyboard_interrupt_returns_1(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """KeyboardInterrupt → exit 1 and the cancel message."""
        with (
            caplog.at_level(logging.DEBUG),
            patch(
                "mcp_coder.cli.commands.verify.execute_verify",
                side_effect=KeyboardInterrupt(),
            ),
        ):
            rc = run_command(ENTRIES["verify"], _args("verify"))

        assert rc == 1
        assert "CLI interrupted by user" in caplog.text
        assert "Operation cancelled by user." in caplog.text

    @pytest.mark.usefixtures("quiet_setup")
    def test_exception_returns_2(self, caplog: pytest.LogCaptureFixture) -> None:
        """Any other exception → exit 2 and the logged error."""
        with (
            caplog.at_level(logging.DEBUG),
            patch(
                "mcp_coder.cli.commands.verify.execute_verify",
                side_effect=RuntimeError("boom"),
            ),
        ):
            rc = run_command(ENTRIES["verify"], _args("verify"))

        assert rc == 2
        assert "Unexpected error in CLI: boom" in caplog.text


class TestDispatch:
    """Handler dispatch and help routing."""

    @pytest.mark.usefixtures("quiet_setup")
    def test_help_flag_with_command_routes_to_help(self) -> None:
        """--help with a command prints the overview and skips the handler."""
        args = _args("verify")
        args.help = True
        with (
            patch("mcp_coder.cli.help.get_help_text", return_value="HELP") as help_text,
            patch("mcp_coder.cli.commands.verify.execute_verify") as verify,
            patch("builtins.print") as mock_print,
        ):
            rc = run_command(ENTRIES["verify"], args)

        assert rc == 0
        help_text.assert_called_once()
        mock_print.assert_called_once_with("HELP")
        verify.assert_not_called()

    def test_handler_gets_resolved_log_level(self, quiet_setup: MagicMock) -> None:
        """The handler receives args with the resolved log level."""
        with patch(
            "mcp_coder.cli.commands.coordinator.commands.execute_coordinator",
            return_value=0,
        ) as handler:
            rc = run_command(ENTRIES["coordinator"], _args("coordinator"))

        assert rc == 0
        quiet_setup.assert_called_once_with("INFO")
        assert handler.call_args[0][0].log_level == "INFO"

    @pytest.mark.usefixtures("quiet_setup")
    def test_returns_handler_exit_code(self) -> None:
        """The handler's exit code is returned unchanged."""
        with patch(
            "mcp_coder.cli.commands.check_file_sizes.execute_check_file_sizes",
            return_value=3,
        ):
            args = _args("check", check_subcommand="file-size")
            assert run_command(ENTRIES["check file-size"], args) == 3

    def test_no_command_skips_traffic_log_context(self) -> None:
        """Without a command the traffic-log context is not set."""
        with (
            patch("mcp_coder.cli.pipeline.setup_logging"),
            patch("mcp_coder.utils.ssl_setup.ensure_truststore") as truststore,
            patch("mcp_coder.mcp_workspace_github.set_traffic_log_context") as ctx,
            patch("builtins.print"),
        ):
            rc = run_command(ENTRIES["help"], _args(None))

        assert rc == 0
        ctx.assert_not_called()
        truststore.assert_called_once()
