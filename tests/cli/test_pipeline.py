"""Tests for the CLI run pipeline."""

import argparse
import logging
import os
import re
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.context import CommandContext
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


_CREATE_PLAN = "mcp_coder.cli.commands.create_plan.execute_create_plan"
_RESOLVE_CTX = "mcp_coder.cli.context.resolve_workflow_context"
_FIX_CONFLICT = "mcp_coder.cli.commands.fix_conflict.execute_fix_conflict"
_RESOLVE_FC_CTX = "mcp_coder.cli.context.resolve_fix_conflict_context"


class _Abort(BaseException):
    """A BaseException subclass, like WorkflowAbort."""


def _create_plan_args() -> argparse.Namespace:
    return _args(
        "create-plan",
        issue_number=5,
        project_dir=None,
        llm_method=None,
        mcp_config=None,
        settings=None,
        update_issue_labels=None,
        post_issue_comments=None,
    )


@pytest.mark.usefixtures("quiet_setup")
class TestWorkflowBoundary:
    """Context resolution and the workflow error boundary for context entries."""

    def test_handler_gets_args_and_context(self) -> None:
        """The handler receives args and the resolved context; its code is returned."""
        ctx = CommandContext(project_dir=Path("/p"), provider="claude")
        args = _create_plan_args()
        with (
            patch(_RESOLVE_CTX, return_value=ctx) as resolve,
            patch(_CREATE_PLAN, return_value=4) as handler,
        ):
            rc = run_command(ENTRIES["create-plan"], args)

        assert rc == 4
        resolve.assert_called_once_with("create-plan", args, auto_merge=False)
        handler.assert_called_once_with(args, ctx)

    @pytest.mark.parametrize(
        ("name", "handler", "auto_merge"),
        [
            ("implement", "implement.execute_implement", False),
            ("review-plan", "review.execute_review_plan", False),
            (
                "review-implementation",
                "review.execute_review_implementation",
                False,
            ),
            ("create-pr", "create_pr.execute_create_pr", True),
            ("fix-ci", "fix_ci.execute_fix_ci", True),
        ],
    )
    def test_converted_commands_resolve_context_and_name_errors(
        self,
        name: str,
        handler: str,
        auto_merge: bool,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Context resolution gets the entry's auto_merge; errors name the command."""
        ctx = CommandContext(project_dir=Path("/p"), provider="claude")
        args = _args(name)
        with (
            caplog.at_level(logging.DEBUG),
            patch(_RESOLVE_CTX, return_value=ctx) as resolve,
            patch(
                f"mcp_coder.cli.commands.{handler}", side_effect=RuntimeError("boom")
            ) as mock_handler,
        ):
            rc = run_command(ENTRIES[name], args)

        assert rc == 1
        resolve.assert_called_once_with(name, args, auto_merge=auto_merge)
        mock_handler.assert_called_once_with(args, ctx)
        assert f"Unexpected error in {name} command: boom" in caplog.text

    def test_fix_conflict_uses_its_own_resolver(self) -> None:
        """The fix-conflict entry resolves its context with its own resolver."""
        ctx = CommandContext(project_dir=Path("/p"), provider="claude")
        args = _args("fix-conflict")
        with (
            patch(_RESOLVE_FC_CTX, return_value=ctx) as resolve_fc,
            patch(_RESOLVE_CTX) as resolve_workflow,
            patch(_FIX_CONFLICT, return_value=3) as handler,
        ):
            rc = run_command(ENTRIES["fix-conflict"], args)

        assert rc == 3
        resolve_fc.assert_called_once_with(args)
        resolve_workflow.assert_not_called()
        handler.assert_called_once_with(args, ctx)

    @pytest.mark.parametrize(
        ("resolve_error", "handler_error", "message"),
        [
            (
                ValueError("Directory does not exist"),
                None,
                "Invalid project directory: Directory does not exist",
            ),
            (KeyboardInterrupt(), None, "Operation cancelled by user."),
            (
                None,
                RuntimeError("boom"),
                "Unexpected error in fix-conflict command: boom",
            ),
        ],
    )
    def test_fix_conflict_errors(
        self,
        resolve_error: BaseException | None,
        handler_error: BaseException | None,
        message: str,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """fix-conflict errors go through the workflow boundary with its name."""
        ctx = CommandContext(project_dir=Path("/p"), provider="claude")
        with (
            caplog.at_level(logging.DEBUG),
            patch(_RESOLVE_FC_CTX, return_value=ctx, side_effect=resolve_error),
            patch(_FIX_CONFLICT, side_effect=handler_error),
        ):
            rc = run_command(ENTRIES["fix-conflict"], _args("fix-conflict"))

        assert rc == 1
        assert message in caplog.messages
        assert "CLI interrupted by user" not in caplog.text
        assert "Unexpected error in CLI" not in caplog.text

    def test_value_error_is_invalid_project_dir(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """ValueError from resolution → exit 1 and the invalid-directory error."""
        with (
            caplog.at_level(logging.DEBUG),
            patch(_RESOLVE_CTX, side_effect=ValueError("Directory does not exist")),
            patch(_CREATE_PLAN) as handler,
        ):
            rc = run_command(ENTRIES["create-plan"], _create_plan_args())

        assert rc == 1
        assert "Invalid project directory: Directory does not exist" in caplog.text
        handler.assert_not_called()

    def test_keyboard_interrupt_only_cancel_message(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """KeyboardInterrupt → exit 1 and only the cancel message, not the CLI one."""
        with (
            caplog.at_level(logging.DEBUG),
            patch(_RESOLVE_CTX, side_effect=KeyboardInterrupt()),
        ):
            rc = run_command(ENTRIES["create-plan"], _create_plan_args())

        assert rc == 1
        assert "Operation cancelled by user." in caplog.messages
        assert "CLI interrupted by user" not in caplog.text

    def test_handler_error_is_unexpected_error(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """An exception from the handler → exit 1 and the command's error line."""
        ctx = CommandContext(project_dir=Path("/p"), provider="claude")
        with (
            caplog.at_level(logging.DEBUG),
            patch(_RESOLVE_CTX, return_value=ctx),
            patch(_CREATE_PLAN, side_effect=RuntimeError("boom")),
        ):
            rc = run_command(ENTRIES["create-plan"], _create_plan_args())

        assert rc == 1
        assert "Unexpected error in create-plan command: boom" in caplog.text
        assert "Unexpected error in CLI" not in caplog.text

    def test_mcp_config_not_found_is_unexpected_error(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """FileNotFoundError from resolve_mcp_config_path takes the generic branch."""
        ctx_mod = "mcp_coder.cli.context"
        with (
            caplog.at_level(logging.DEBUG),
            patch(f"{ctx_mod}.resolve_project_dir", return_value=Path("/p")),
            patch(f"{ctx_mod}.log_command_startup"),
            patch(f"{ctx_mod}.enable_crash_logging"),
            patch(f"{ctx_mod}.resolve_claude_cwd", return_value=Path("/p")),
            patch(f"{ctx_mod}.resolve_llm_method", return_value=("claude", "default")),
            patch(f"{ctx_mod}.parse_llm_method_from_args", return_value="claude"),
            patch(
                f"{ctx_mod}.resolve_mcp_config_path",
                side_effect=FileNotFoundError("no .mcp.json"),
            ),
            patch(_CREATE_PLAN) as handler,
        ):
            rc = run_command(ENTRIES["create-plan"], _create_plan_args())

        assert rc == 1
        assert "Unexpected error in create-plan command: no .mcp.json" in caplog.text
        handler.assert_not_called()

    def test_base_exception_propagates(self) -> None:
        """A BaseException subclass passes through both boundaries."""
        ctx = CommandContext(project_dir=Path("/p"), provider="claude")
        with (
            patch(_RESOLVE_CTX, return_value=ctx),
            patch(_CREATE_PLAN, side_effect=_Abort()),
            pytest.raises(_Abort),
        ):
            run_command(ENTRIES["create-plan"], _create_plan_args())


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
