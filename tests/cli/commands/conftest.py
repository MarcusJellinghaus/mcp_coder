"""Shared test fixtures for CLI commands tests."""

from collections.abc import Generator, Sequence
from typing import Any
from unittest.mock import patch

import pytest

from mcp_coder.utils.verify_render import Line, render_rows


def _render(lines: Sequence[Line]) -> str:
    """Render a section's lines to text (test helper)."""
    return "\n".join(render_rows(lines))


@pytest.fixture
def mock_labels_config() -> dict[str, Any]:
    """Fixture providing standard mock labels configuration.

    This fixture reduces duplication across coordinator tests by providing
    a consistent mock label configuration structure.

    Returns:
        Dict with 'workflow_labels' and 'ignore_labels' keys matching
        the structure from config/labels.json
    """
    return {
        "workflow_labels": [
            {
                "name": "status-02:awaiting-planning",
                "category": "bot_pickup",
                "internal_id": "awaiting_planning",
            },
            {
                "name": "status-03:planning",
                "category": "bot_busy",
                "internal_id": "planning",
            },
            {
                "name": "status-05:plan-ready",
                "category": "bot_pickup",
                "internal_id": "plan_ready",
            },
            {
                "name": "status-06:implementing",
                "category": "bot_busy",
                "internal_id": "implementing",
            },
            {
                "name": "status-08:ready-pr",
                "category": "bot_pickup",
                "internal_id": "ready_pr",
            },
            {
                "name": "status-09:pr-creating",
                "category": "bot_busy",
                "internal_id": "pr_creating",
            },
        ],
        "ignore_labels": [
            {
                "name": "Overview",
                "color": "d4c5f9",
                "description": "Groups other issues; not processed by mcp-coder.",
            }
        ],
    }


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
