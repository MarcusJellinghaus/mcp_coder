#!/usr/bin/env python3
"""Integration tests for --mcp-config CLI argument parsing and flow.

This module tests end-to-end flow from CLI argument parsing through command execution
to LLM provider invocation. Tests verify that --mcp-config argument is properly parsed
and passed through to the underlying Claude CLI provider.

These tests follow TDD approach - written BEFORE CLI implementation.
Tests are expected to FAIL until Step 4 (CLI argument implementation) is completed.
"""

import argparse
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import patch

import pytest

# Import CLI components
from mcp_coder.cli.commands.implement import execute_implement
from mcp_coder.cli.commands.prompt import execute_prompt
from mcp_coder.cli.context import resolve_workflow_context
from mcp_coder.cli.main import create_parser
from mcp_coder.utils.subprocess_runner import CommandResult


class _StreamMock:
    """Mimics stream_subprocess output: iterable NDJSON lines + a .result."""

    def __init__(
        self, stdout: str, return_code: int = 0, timed_out: bool = False
    ) -> None:
        self._lines = stdout.split("\n") if stdout else []
        self._result = CommandResult(
            return_code=return_code,
            stdout="",
            stderr="",
            timed_out=timed_out,
        )

    def __iter__(self) -> Iterator[str]:
        return iter(self._lines)

    @property
    def result(self) -> CommandResult:
        return self._result


class TestMcpConfigIntegration:
    """Integration tests for --mcp-config CLI argument."""

    @pytest.fixture
    def temp_mcp_config(self, tmp_path: Path) -> str:
        """Create temporary MCP config file.

        Args:
            tmp_path: pytest temporary directory fixture

        Returns:
            str: Path to temporary MCP config file
        """
        config_file = tmp_path / ".mcp.test.json"
        config_file.write_text('{"mcpServers": {}}')
        return str(config_file)

    @pytest.fixture
    def mock_subprocess_success(self) -> _StreamMock:
        """Mock successful streaming subprocess execution.

        Returns:
            _StreamMock: Iterable stream-json (NDJSON) lines with a result message.
        """
        return _StreamMock(
            '{"type": "assistant", "message": {"content": '
            '[{"type": "text", "text": "Test response"}]}}\n'
            '{"type": "result", "session_id": "test-123", "result": "Test response"}'
        )

    def test_implement_with_mcp_config_argument(
        self,
        temp_mcp_config: str,
        mock_subprocess_success: _StreamMock,
        tmp_path: Path,
    ) -> None:
        """Verify implement command accepts and uses --mcp-config.

        This tests the most complex command (implement) to verify that:
        1. CLI parser accepts --mcp-config argument
        2. Argument is passed through command execution chain
        3. Underlying LLM provider receives mcp_config parameter
        4. Command constructs proper flags for Claude CLI

        Args:
            temp_mcp_config: Fixture providing temporary config file path
            mock_subprocess_success: Fixture providing mocked subprocess result
            tmp_path: pytest temporary directory fixture
        """
        # Parse real CLI args; --mcp-config is relative, so it must be resolved
        # against --project-dir by the real resolve_mcp_config_path.
        args = create_parser().parse_args(
            [
                "implement",
                "--project-dir",
                str(tmp_path),
                "--llm-method",
                "claude",
                "--mcp-config",
                Path(temp_mcp_config).name,
            ]
        )

        # Only the git-repo check, crash logging and the workflow itself are
        # mocked: tmp_path is not a git repo, and the workflow logic is out of
        # scope. The MCP config resolution runs for real.
        with (
            patch("mcp_coder.cli.context.resolve_project_dir", return_value=tmp_path),
            patch("mcp_coder.cli.context.enable_crash_logging"),
            patch(
                "mcp_coder.cli.commands.implement.run_implement_workflow",
                return_value=0,
            ) as mock_workflow,
        ):
            ctx = resolve_workflow_context("implement", args)
            result = execute_implement(args, ctx)

        assert result == 0
        expected_mcp_config = str(Path(temp_mcp_config).resolve())
        assert ctx.mcp_config == expected_mcp_config
        mock_workflow.assert_called_once()
        workflow_args = mock_workflow.call_args.args
        assert workflow_args[0] == tmp_path.resolve()
        assert workflow_args[1] == "claude"
        assert workflow_args[2] == expected_mcp_config

    def test_prompt_with_mcp_config_argument(
        self, temp_mcp_config: str, mock_subprocess_success: _StreamMock
    ) -> None:
        """Verify prompt command (simplest) accepts and uses --mcp-config.

        This tests the simplest command to verify basic functionality:
        1. CLI parser accepts --mcp-config for prompt command
        2. Parameter flows through to LLM provider
        3. Command executes successfully with mcp_config

        Args:
            temp_mcp_config: Fixture providing temporary config file path
            mock_subprocess_success: Fixture providing mocked subprocess result
        """
        with (
            patch(
                "mcp_coder.llm.providers.claude.claude_code_cli_streaming.stream_subprocess"
            ) as mock_execute,
            patch(
                "mcp_coder.llm.providers.claude.claude_code_cli_streaming._find_claude_executable"
            ) as mock_find,
        ):
            # Setup mocks
            mock_find.return_value = "claude"
            mock_execute.return_value = mock_subprocess_success

            # Create args with mcp_config parameter
            # Use output_format="json" to go through blocking prompt_llm path
            args = argparse.Namespace(
                prompt="Test question",
                project_dir=None,
                llm_method="claude",
                output_format="json",
                store_response=False,
                timeout=60,
                session_id=None,
                continue_session=False,
                continue_session_from=None,
                mcp_config=temp_mcp_config,
                settings=None,
            )

            # Execute command
            result = execute_prompt(args)

            # Verify command succeeded
            assert result == 0

            # Verify execute_subprocess was called
            assert mock_execute.called

            # Verify command contains mcp_config flags
            call_args = mock_execute.call_args
            command = call_args[0][0]  # First positional argument is the command list

            assert "--mcp-config" in command
            assert temp_mcp_config in command
            assert "--strict-mcp-config" in command

            # NOTE: This test will FAIL until Step 4 implements CLI argument

    def test_mcp_config_not_required(
        self, mock_subprocess_success: _StreamMock, tmp_path: Path
    ) -> None:
        """Verify commands work without explicit --mcp-config (backward compatibility).

        This ensures that commands work without an explicit --mcp-config.
        Uses a tmp_path with no .mcp.json to verify auto-detection does not
        inject --mcp-config when no config file exists.
        """
        import os

        original_cwd = os.getcwd()
        try:
            # Change to tmp_path which has no .mcp.json
            os.chdir(tmp_path)

            with (
                patch(
                    "mcp_coder.llm.providers.claude.claude_code_cli_streaming.stream_subprocess"
                ) as mock_execute,
                patch(
                    "mcp_coder.llm.providers.claude.claude_code_cli_streaming._find_claude_executable"
                ) as mock_find,
            ):
                # Setup mocks
                mock_find.return_value = "claude"
                mock_execute.return_value = mock_subprocess_success

                # Create args with mcp_config=None and no project_dir
                # Use output_format="json" to go through blocking prompt_llm path
                args = argparse.Namespace(
                    prompt="Test question",
                    project_dir=None,
                    llm_method="claude",
                    output_format="json",
                    store_response=False,
                    timeout=60,
                    session_id=None,
                    continue_session=False,
                    continue_session_from=None,
                    mcp_config=None,
                    settings=None,
                )

                # Execute command
                result = execute_prompt(args)

                # Verify command succeeded (backward compatibility)
                assert result == 0

                # Verify execute_subprocess was called
                assert mock_execute.called

                # Verify command does NOT contain --mcp-config flags
                # (no .mcp.json exists in tmp_path, so auto-detection finds nothing)
                call_args = mock_execute.call_args
                command = call_args[0][0]
                assert "--mcp-config" not in command
                assert "--strict-mcp-config" not in command
        finally:
            os.chdir(original_cwd)

    def test_mcp_config_with_relative_path(
        self, tmp_path: Path, mock_subprocess_success: _StreamMock
    ) -> None:
        """Verify relative paths work for --mcp-config.

        Args:
            tmp_path: pytest temporary directory fixture
            mock_subprocess_success: Fixture providing mocked subprocess result
        """
        # Create config with relative path
        relative_config = ".mcp.test.json"
        (tmp_path / relative_config).write_text('{"mcpServers": {}}')

        import os

        original_cwd = os.getcwd()
        try:
            # Change to tmp_path directory so relative path resolution works
            os.chdir(tmp_path)

            with (
                patch(
                    "mcp_coder.llm.providers.claude.claude_code_cli_streaming.stream_subprocess"
                ) as mock_execute,
                patch(
                    "mcp_coder.llm.providers.claude.claude_code_cli_streaming._find_claude_executable"
                ) as mock_find,
            ):
                # Setup mocks
                mock_find.return_value = "claude"
                mock_execute.return_value = mock_subprocess_success

                # Create args with relative mcp_config path
                # Use output_format="json" to go through blocking prompt_llm path
                args = argparse.Namespace(
                    prompt="Test question",
                    project_dir=None,
                    llm_method="claude",
                    output_format="json",
                    store_response=False,
                    timeout=60,
                    session_id=None,
                    continue_session=False,
                    continue_session_from=None,
                    mcp_config=relative_config,
                    settings=None,
                )

                # Execute command
                result = execute_prompt(args)

                # Verify command succeeded
                assert result == 0

                # Verify execute_subprocess was called
                assert mock_execute.called

                # Verify command contains an absolute path (relative path was resolved)
                call_args = mock_execute.call_args
                command = call_args[0][0]

                assert "--mcp-config" in command
                # The path should be absolute now
                mcp_config_index = command.index("--mcp-config") + 1
                resolved_path = command[mcp_config_index]
                assert Path(resolved_path).is_absolute()

        finally:
            # Restore original working directory
            os.chdir(original_cwd)

            # NOTE: This test verifies that relative paths are resolved to absolute paths


class TestMcpConfigCLIParser:
    """Test CLI argument parser for --mcp-config argument."""

    def test_implement_parser_accepts_mcp_config(self) -> None:
        """Verify implement command parser accepts --mcp-config argument.

        NOTE: This test will FAIL until Step 4 adds --mcp-config to implement_parser.
        """
        parser = create_parser()

        # Parse implement command with --mcp-config
        args = parser.parse_args(
            [
                "implement",
                "--mcp-config",
                ".mcp.linux.json",
                "--llm-method",
                "claude",
            ]
        )

        assert hasattr(args, "mcp_config")
        assert args.mcp_config == ".mcp.linux.json"

    def test_prompt_parser_accepts_mcp_config(self) -> None:
        """Verify prompt command parser accepts --mcp-config argument.

        NOTE: This test will FAIL until Step 4 adds --mcp-config to prompt_parser.
        """
        parser = create_parser()

        # Parse prompt command with --mcp-config
        args = parser.parse_args(
            ["prompt", "test question", "--mcp-config", ".mcp.linux.json"]
        )

        assert hasattr(args, "mcp_config")
        assert args.mcp_config == ".mcp.linux.json"

    def test_create_plan_parser_accepts_mcp_config(self) -> None:
        """Verify create-plan command parser accepts --mcp-config argument.

        NOTE: This test will FAIL until Step 4 adds --mcp-config to create_plan_parser.
        """
        parser = create_parser()

        # Parse create-plan command with --mcp-config
        args = parser.parse_args(
            ["create-plan", "123", "--mcp-config", ".mcp.linux.json"]
        )

        assert hasattr(args, "mcp_config")
        assert args.mcp_config == ".mcp.linux.json"

    def test_create_pr_parser_accepts_mcp_config(self) -> None:
        """Verify create-pr command parser accepts --mcp-config argument.

        NOTE: This test will FAIL until Step 4 adds --mcp-config to create_pr_parser.
        """
        parser = create_parser()

        # Parse create-pr command with --mcp-config
        args = parser.parse_args(["create-pr", "--mcp-config", ".mcp.linux.json"])

        assert hasattr(args, "mcp_config")
        assert args.mcp_config == ".mcp.linux.json"

    def test_commit_parser_rejects_mcp_config(self) -> None:
        """Verify commit command does NOT accept --mcp-config.

        Commit message generation is text-in/text-out (diff → message),
        no MCP tool use is involved, so --mcp-config is not applicable.
        """
        parser = create_parser()

        with pytest.raises(SystemExit):
            parser.parse_args(["commit", "--mcp-config", ".mcp.linux.json"])

    def test_mcp_config_is_optional(self) -> None:
        """Verify --mcp-config argument is optional (backward compatibility).

        This test should PASS even before Step 4 implementation,
        as it validates existing behavior is preserved.
        """
        parser = create_parser()

        # Parse commands WITHOUT --mcp-config (should not fail)
        args_prompt = parser.parse_args(["prompt", "test question"])
        args_implement = parser.parse_args(["implement"])

        # Commands should parse successfully without mcp_config
        # (mcp_config will be None or not present)
        assert args_prompt.command == "prompt"
        assert args_implement.command == "implement"
