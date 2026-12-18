"""Tests for the coordinator's change-detected repo-alerts log lines."""

import json
import logging
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.mcp_workspace_github import (
    GitHubRateLimitError,
    RepoAlertKind,
    RepoAlerts,
    RepoIdentifier,
)
from mcp_coder.workflows.coordinator import repo_alerts as module
from mcp_coder.workflows.coordinator.repo_alerts import (
    STATE_FILE_NAME,
    log_repo_alerts,
    repo_alerts_state_path,
)

_MODULE = "mcp_coder.workflows.coordinator.repo_alerts"
_LOGGER = _MODULE
REPO = RepoIdentifier.from_full_name("owner/repo")


def _kind(
    count: int = 0,
    severity_counts: dict[str, int] | None = None,
    *,
    unavailable: str | None = None,
) -> RepoAlertKind:
    return {
        "count": count,
        "truncated": False,
        "items": [],
        "unavailable": unavailable,
        "severity_counts": severity_counts or {},
    }


def _alerts(
    dependabot: RepoAlertKind | None = None,
    secret_scanning: RepoAlertKind | None = None,
    fetched_at: str = "2026-12-18T10:00:00+00:00",
) -> RepoAlerts:
    return {
        "dependabot": dependabot or _kind(),
        "secret_scanning": secret_scanning or _kind(),
        "code_scanning": _kind(),
        "fetched_at": fetched_at,
    }


@pytest.fixture
def state_path(tmp_path: Path) -> Iterator[Path]:
    """Keep the state file under tmp_path.

    Yields:
        The patched state file path.
    """
    path = tmp_path / "app" / STATE_FILE_NAME
    with patch(f"{_MODULE}.repo_alerts_state_path", return_value=path):
        yield path


@pytest.fixture
def get_alerts() -> Iterator[MagicMock]:
    """Patch the cached alerts read.

    Yields:
        The patched ``get_repo_alerts``.
    """
    with patch(f"{_MODULE}.get_repo_alerts") as mock_get:
        yield mock_get


def _run(caplog: pytest.LogCaptureFixture, *, force: bool = False) -> list[str]:
    caplog.clear()
    with caplog.at_level(logging.INFO, logger=_LOGGER):
        log_repo_alerts(REPO, MagicMock(), force=force, enabled=True)
    return [
        f"{r.levelname}: {r.getMessage()}" for r in caplog.records if r.name == _LOGGER
    ]


def test_state_path_is_in_app_data() -> None:
    """The state file lives in the user app data dir."""
    assert repo_alerts_state_path().name == "coordinator_repo_alerts.json"


def test_disabled_reads_nothing(state_path: Path, get_alerts: MagicMock) -> None:
    """With enabled=False, GitHub is not read and no file is written."""
    log_repo_alerts(REPO, MagicMock(), force=True, enabled=False)
    get_alerts.assert_not_called()
    assert not state_path.exists()


def test_first_run_warns_then_identical_run_is_silent(
    state_path: Path, get_alerts: MagicMock, caplog: pytest.LogCaptureFixture
) -> None:
    """New alerts log one WARNING; the same alerts again log nothing."""
    get_alerts.return_value = _alerts(
        dependabot=_kind(2, {"high": 1, "low": 1}), secret_scanning=_kind(1)
    )
    assert _run(caplog) == [
        "WARNING: Security alerts in owner/repo: 2 Dependabot (1 high, 1 low), 1 secret"
    ]
    assert "owner/repo" in json.loads(state_path.read_text(encoding="utf-8"))
    assert _run(caplog) == []


def test_severity_change_warns_again(
    state_path: Path, get_alerts: MagicMock, caplog: pytest.LogCaptureFixture
) -> None:
    """A severity change with the same count is a change."""
    get_alerts.return_value = _alerts(dependabot=_kind(1, {"medium": 1}))
    assert len(_run(caplog)) == 1
    get_alerts.return_value = _alerts(dependabot=_kind(1, {"high": 1}))
    assert _run(caplog) == [
        "WARNING: Security alerts in owner/repo: 1 Dependabot (1 high)"
    ]
    assert state_path.exists()


def test_alerts_cleared_logs_info(
    state_path: Path, get_alerts: MagicMock, caplog: pytest.LogCaptureFixture
) -> None:
    """Alerts that went away log one INFO line."""
    get_alerts.return_value = _alerts(dependabot=_kind(1, {"low": 1}))
    _run(caplog)
    get_alerts.return_value = _alerts()
    assert _run(caplog) == ["INFO: Security alerts in owner/repo: no open alerts"]
    assert state_path.exists()


def test_zero_alerts_with_unreadable_kind_logs_info(
    state_path: Path, get_alerts: MagicMock, caplog: pytest.LogCaptureFixture
) -> None:
    """An unreadable kind without open alerts is INFO, with the reason."""
    get_alerts.return_value = _alerts(secret_scanning=_kind(unavailable="403: denied"))
    assert _run(caplog) == [
        "INFO: Security alerts in owner/repo: no open alerts;"
        " not readable: secret (403: denied)"
    ]
    assert state_path.exists()


def test_fetched_at_change_alone_is_silent(
    state_path: Path, get_alerts: MagicMock, caplog: pytest.LogCaptureFixture
) -> None:
    """A new fetch time with the same alerts logs nothing."""
    get_alerts.return_value = _alerts(dependabot=_kind(1, {"low": 1}))
    _run(caplog)
    get_alerts.return_value = _alerts(
        dependabot=_kind(1, {"low": 1}), fetched_at="2026-12-18T11:00:00+00:00"
    )
    assert _run(caplog) == []
    assert state_path.exists()


def test_rate_limit_is_reraised(state_path: Path, get_alerts: MagicMock) -> None:
    """A rate limit propagates to the cycle's handlers."""
    get_alerts.side_effect = GitHubRateLimitError("limited")
    with pytest.raises(GitHubRateLimitError):
        log_repo_alerts(REPO, MagicMock(), force=False, enabled=True)
    assert not state_path.exists()


def test_other_error_logs_info_and_keeps_state(
    state_path: Path, get_alerts: MagicMock, caplog: pytest.LogCaptureFixture
) -> None:
    """Any other read error is one INFO line; the state file is untouched."""
    get_alerts.return_value = _alerts(dependabot=_kind(1, {"low": 1}))
    _run(caplog)
    before = state_path.read_text(encoding="utf-8")
    get_alerts.side_effect = RuntimeError("boom")
    lines = _run(caplog)
    assert len(lines) == 1
    assert lines[0].startswith("INFO: ")
    assert "owner/repo" in lines[0] and "boom" in lines[0]
    assert state_path.read_text(encoding="utf-8") == before


def test_force_is_passed_through(state_path: Path, get_alerts: MagicMock) -> None:
    """``force`` reaches get_repo_alerts with the given manager."""
    get_alerts.return_value = _alerts()
    manager = MagicMock()
    log_repo_alerts(REPO, manager, force=True, enabled=True)
    get_alerts.assert_called_once_with(manager, force=True)
    assert state_path.exists()


def test_invalid_state_file_reads_as_empty(
    state_path: Path, get_alerts: MagicMock, caplog: pytest.LogCaptureFixture
) -> None:
    """A corrupt state file counts as no previous signature."""
    state_path.parent.mkdir(parents=True)
    state_path.write_text("not json", encoding="utf-8")
    get_alerts.return_value = _alerts(dependabot=_kind(1, {"low": 1}))
    assert len(_run(caplog)) == 1
    assert "owner/repo" in json.loads(state_path.read_text(encoding="utf-8"))


def test_write_error_logs_info(
    state_path: Path, get_alerts: MagicMock, caplog: pytest.LogCaptureFixture
) -> None:
    """A failed state write is one INFO line after the alerts line."""
    get_alerts.return_value = _alerts(dependabot=_kind(1, {"low": 1}))
    with patch.object(module, "write_text", side_effect=OSError("disk full")):
        lines = _run(caplog)
    assert len(lines) == 2
    assert lines[1].startswith("INFO: ") and "disk full" in lines[1]
