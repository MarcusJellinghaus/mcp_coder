"""Shared test fixtures for CLI commands tests."""

from collections.abc import Generator
from unittest.mock import patch

import pytest


@pytest.fixture(autouse=True)
def _mock_resolve_claude_settings_path() -> Generator[None, None, None]:
    """Auto-mock resolve_claude_settings_path to return None across CLI command modules.

    Prevents tests from auto-detecting the real project's .claude/settings.local.json
    when args.settings is None. Tests can override by patching the function explicitly.
    """
    modules = [
        "mcp_coder.cli.commands.check_branch_status",
        "mcp_coder.cli.commands.icoder",
        "mcp_coder.cli.commands.prompt",
        "mcp_coder.cli.context",
    ]
    from contextlib import ExitStack

    with ExitStack() as stack:
        for mod in modules:
            stack.enter_context(
                patch(f"{mod}.resolve_claude_settings_path", return_value=None)
            )
        yield


@pytest.fixture(autouse=True)
def _mock_enable_crash_logging() -> Generator[None, None, None]:
    """Auto-mock enable_crash_logging across the workflow command modules.

    Keeps tests from writing empty crash logs to the real filesystem and from
    repointing the pytest worker's faulthandler. Tests can override by patching
    the function explicitly.
    """
    modules = [
        "mcp_coder.cli.context",
    ]
    from contextlib import ExitStack

    with ExitStack() as stack:
        for mod in modules:
            stack.enter_context(patch(f"{mod}.enable_crash_logging"))
        yield
