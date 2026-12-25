"""Shared fixtures for coordinator command tests."""

from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.mcp_workspace_github import BodyTrust, BodyTrustResult


@pytest.fixture(autouse=True)
def _dispatch_lock_in_tmp(tmp_path: Path) -> Iterator[Path]:
    """Keep cycles off the real ~/.mcp_coder lock (xdist workers, a running coordinator).

    Yields:
        The lock file path used by the coordinator cycle module.
    """
    path = tmp_path / "coordinator_dispatch.lock"
    with patch(
        "mcp_coder.workflows.coordinator.cycle.dispatch_lock_path", return_value=path
    ):
        yield path


@pytest.fixture(autouse=True)
def _budget_state_in_tmp(tmp_path: Path) -> Iterator[Path]:
    """Keep ``--all`` runs off the real ~/.mcp_coder budget state and rate-limit cache.

    Yields:
        The budget state file path used by the coordinator command.
    """
    path = tmp_path / "coordinator_budget.json"
    with (
        patch(
            "mcp_coder.cli.commands.coordinator.commands.budget_state_path",
            return_value=path,
        ),
        patch(
            "mcp_coder.cli.commands.coordinator.commands.get_rate_limit_status",
            return_value={},
        ),
    ):
        yield path


@pytest.fixture(autouse=True)
def _trusted_issue_bodies() -> Iterator[MagicMock]:
    """Treat every issue body as trusted unless a test patches otherwise.

    Yields:
        The patched ``evaluate_body_trust`` in the coordinator cycle module.
    """
    with patch(
        "mcp_coder.workflows.coordinator.cycle.evaluate_body_trust",
        return_value=BodyTrustResult(status=BodyTrust.TRUSTED, reason=""),
    ) as mock_trust:
        yield mock_trust


@pytest.fixture(autouse=True)
def _no_untrusted_launch_keys() -> Iterator[MagicMock]:
    """Keep the status command's trust lookups off GitHub.

    Yields:
        The patched ``find_untrusted_launch_keys``, returning an empty set.
    """
    with patch(
        "mcp_coder.workflows.vscodeclaude.cycle.find_untrusted_launch_keys",
        return_value=set(),
    ) as mock_finder:
        yield mock_finder


@pytest.fixture(autouse=True)
def _no_dispatch_sleep() -> Iterator[MagicMock]:
    """Keep the delay between dispatches from sleeping.

    Yields:
        The patched ``sleep`` in the coordinator cycle module.
    """
    with patch("mcp_coder.workflows.coordinator.cycle.sleep") as mock_sleep:
        yield mock_sleep


@pytest.fixture(autouse=True)
def _dispatch_delay() -> Iterator[MagicMock]:
    """Keep the run off the real user config for the dispatch delay.

    Yields:
        The patched ``get_dispatch_delay_seconds``, returning 15.
    """
    with patch(
        "mcp_coder.cli.commands.coordinator.commands.get_dispatch_delay_seconds",
        return_value=15,
    ) as mock_delay:
        yield mock_delay


@pytest.fixture(autouse=True)
def _no_pr_health() -> Iterator[MagicMock]:
    """Keep coordinator runs from running real PR-health checks.

    Yields:
        The patched ``check_pr_health`` in the coordinator cycle module,
        returning no escalations.
    """
    with patch(
        "mcp_coder.workflows.coordinator.cycle.check_pr_health",
        return_value={},
    ) as mock_pr_health:
        yield mock_pr_health


@pytest.fixture(autouse=True)
def _no_repo_alerts() -> Iterator[MagicMock]:
    """Keep coordinator runs off GitHub's alert endpoints and the real app-data dir.

    Yields:
        The patched ``log_repo_alerts`` in the coordinator cycle module.
    """
    with patch(
        "mcp_coder.workflows.coordinator.cycle.log_repo_alerts"
    ) as mock_repo_alerts:
        yield mock_repo_alerts
