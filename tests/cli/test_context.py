"""Tests for the shared workflow command context."""

import argparse
import dataclasses
import logging
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import DEFAULT, MagicMock, call, patch

import pytest

from mcp_coder.cli.context import (
    CommandContext,
    resolve_fix_conflict_context,
    resolve_workflow_context,
)

_CTX = "mcp_coder.cli.context"

_RESOLVERS = (
    "resolve_project_dir",
    "log_command_startup",
    "enable_crash_logging",
    "resolve_claude_cwd",
    "resolve_llm_method",
    "parse_llm_method_from_args",
    "resolve_mcp_config_path",
    "resolve_claude_settings_path",
    "resolve_issue_interaction_flags",
)


@pytest.fixture(name="resolvers")
def fixture_resolvers() -> Iterator[MagicMock]:
    """Patch every resolver on mcp_coder.cli.context under one shared parent mock."""
    parent = MagicMock()
    with patch.multiple(_CTX, **dict.fromkeys(_RESOLVERS, DEFAULT)) as mocks:
        for name, mock in mocks.items():
            parent.attach_mock(mock, name)
        parent.resolve_project_dir.return_value = Path("/raw/project")
        parent.resolve_claude_cwd.return_value = Path("/claude/cwd")
        parent.resolve_llm_method.return_value = ("claude", "cli argument")
        parent.parse_llm_method_from_args.return_value = "claude"
        parent.resolve_mcp_config_path.return_value = "/abs/.mcp.json"
        parent.resolve_claude_settings_path.return_value = "/abs/settings.json"
        parent.resolve_issue_interaction_flags.return_value = (True, False)
        yield parent


def _args() -> argparse.Namespace:
    return argparse.Namespace(
        project_dir="rel/project",
        llm_method="claude",
        mcp_config=".mcp.json",
        settings="settings.json",
        update_issue_labels=None,
        post_issue_comments=None,
    )


class TestResolveWorkflowContext:
    """Tests for resolve_workflow_context."""

    def test_call_order_and_arguments(self, resolvers: MagicMock) -> None:
        """Resolvers run in the documented order with the documented arguments."""
        args = _args()

        resolve_workflow_context("create-plan", args)

        assert resolvers.mock_calls == [
            call.resolve_project_dir("rel/project"),
            call.log_command_startup("create-plan", Path("/raw/project")),
            call.enable_crash_logging(Path("/raw/project"), "create-plan"),
            call.resolve_claude_cwd(Path("/raw/project")),
            call.resolve_llm_method("claude"),
            call.parse_llm_method_from_args("claude"),
            call.resolve_mcp_config_path(".mcp.json", project_dir="rel/project"),
            call.resolve_claude_settings_path(
                "settings.json", project_dir="rel/project"
            ),
            call.resolve_issue_interaction_flags(args, Path("/claude/cwd")),
        ]

    @pytest.mark.usefixtures("resolvers")
    def test_returns_context(self) -> None:
        """The resolved values land in the returned context."""
        ctx = resolve_workflow_context("create-plan", _args())

        assert ctx == CommandContext(
            project_dir=Path("/claude/cwd"),
            provider="claude",
            mcp_config="/abs/.mcp.json",
            settings_file="/abs/settings.json",
            update_issue_labels=True,
            post_issue_comments=False,
            auto_merge=False,
        )

    @pytest.mark.usefixtures("resolvers")
    def test_logs_project_directory(self, caplog: pytest.LogCaptureFixture) -> None:
        """The Claude working directory is logged at DEBUG."""
        with caplog.at_level(logging.DEBUG, logger=_CTX):
            resolve_workflow_context("create-plan", _args())

        assert f"Project directory: {Path('/claude/cwd')}" in caplog.messages

    def test_auto_merge_resolved_after_issue_flags(self, resolvers: MagicMock) -> None:
        """auto_merge=True resolves auto-merge last, against the Claude cwd."""
        args = _args()
        with patch(f"{_CTX}.resolve_auto_merge", return_value=True) as auto_merge:
            resolvers.attach_mock(auto_merge, "resolve_auto_merge")
            ctx = resolve_workflow_context("create-pr", args, auto_merge=True)

        assert resolvers.mock_calls[-2:] == [
            call.resolve_issue_interaction_flags(args, Path("/claude/cwd")),
            call.resolve_auto_merge(args, Path("/claude/cwd")),
        ]
        assert ctx.auto_merge is True

    @pytest.mark.usefixtures("resolvers")
    def test_auto_merge_not_resolved_by_default(self) -> None:
        """Without auto_merge=True, resolve_auto_merge is not called."""
        with patch(f"{_CTX}.resolve_auto_merge") as auto_merge:
            ctx = resolve_workflow_context("implement", _args())

        auto_merge.assert_not_called()
        assert ctx.auto_merge is False

    def test_value_error_propagates(self, resolvers: MagicMock) -> None:
        """An invalid project dir raises before anything else runs."""
        resolvers.resolve_project_dir.side_effect = ValueError("bad dir")

        with pytest.raises(ValueError, match="bad dir"):
            resolve_workflow_context("create-plan", _args())

        resolvers.log_command_startup.assert_not_called()


@pytest.fixture(name="fc_resolvers")
def fixture_fc_resolvers(resolvers: MagicMock) -> Iterator[MagicMock]:
    """The shared resolver mocks plus resolve_auto_merge, for fix-conflict."""
    with patch(f"{_CTX}.resolve_auto_merge", return_value=True) as auto_merge:
        resolvers.attach_mock(auto_merge, "resolve_auto_merge")
        yield resolvers


class TestResolveFixConflictContext:
    """Tests for resolve_fix_conflict_context."""

    def test_call_order_and_arguments(self, fc_resolvers: MagicMock) -> None:
        """Auto-merge right after crash logging; no Claude cwd, no issue flags."""
        args = _args()

        resolve_fix_conflict_context(args)

        assert fc_resolvers.mock_calls == [
            call.resolve_project_dir("rel/project"),
            call.log_command_startup("fix-conflict", Path("/raw/project")),
            call.enable_crash_logging(Path("/raw/project"), "fix-conflict"),
            call.resolve_auto_merge(args, Path("/raw/project")),
            call.resolve_llm_method("claude"),
            call.parse_llm_method_from_args("claude"),
            call.resolve_mcp_config_path(".mcp.json", project_dir="rel/project"),
            call.resolve_claude_settings_path(
                "settings.json", project_dir="rel/project"
            ),
        ]

    @pytest.mark.usefixtures("fc_resolvers")
    def test_returns_context(self) -> None:
        """The resolved values land in the context; issue flags stay False."""
        ctx = resolve_fix_conflict_context(_args())

        assert ctx == CommandContext(
            project_dir=Path("/raw/project"),
            provider="claude",
            mcp_config="/abs/.mcp.json",
            settings_file="/abs/settings.json",
            update_issue_labels=False,
            post_issue_comments=False,
            auto_merge=True,
        )

    def test_no_settings_skips_settings_resolution(
        self, fc_resolvers: MagicMock
    ) -> None:
        """Without --settings, settings are not resolved (least privilege)."""
        args = _args()
        args.settings = None

        ctx = resolve_fix_conflict_context(args)

        fc_resolvers.resolve_claude_settings_path.assert_not_called()
        assert ctx.settings_file is None

    def test_value_error_propagates(self, fc_resolvers: MagicMock) -> None:
        """An invalid project dir raises before anything else runs."""
        fc_resolvers.resolve_project_dir.side_effect = ValueError("bad dir")

        with pytest.raises(ValueError, match="bad dir"):
            resolve_fix_conflict_context(_args())

        fc_resolvers.log_command_startup.assert_not_called()


class TestCommandContext:
    """Tests for the CommandContext dataclass."""

    def test_is_frozen(self) -> None:
        """Fields cannot be reassigned."""
        ctx = CommandContext(project_dir=Path("/p"), provider="claude")
        with pytest.raises(dataclasses.FrozenInstanceError):
            ctx.provider = "langchain"  # type: ignore[misc]

    def test_defaults(self) -> None:
        """Optional fields default to None / False."""
        ctx = CommandContext(project_dir=Path("/p"), provider="claude")
        assert ctx.mcp_config is None
        assert ctx.settings_file is None
        assert ctx.update_issue_labels is False
        assert ctx.post_issue_comments is False
        assert ctx.auto_merge is False
