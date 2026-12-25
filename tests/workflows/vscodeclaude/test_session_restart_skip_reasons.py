"""Tests for the ``skip_reasons`` sink of ``restart_closed_sessions``."""

import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.vscodeclaude.session_restart import (
    BranchPrepResult,
    restart_closed_sessions,
)
from mcp_coder.workflows.vscodeclaude.types import LaunchOutcome, SessionAction
from tests.github_factories import make_issue_data
from tests.workflows.vscodeclaude.conftest import make_assessment, patch_branch_cache

MODULE = "mcp_coder.workflows.vscodeclaude.session_restart"
STATUS = "status-04:plan-review"
BRANCH_OK = BranchPrepResult(True, None, None)


def _launch_fails(*_args: Any) -> int:
    raise OSError("code.exe not found")


def _setup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    configured: bool = True,
    issue: IssueData | None = None,
    branch: BranchPrepResult = BRANCH_OK,
    workspace_file: bool = True,
    launch_error: bool = False,
) -> tuple[str, dict[str, dict[int, IssueData]]]:
    """Write one closed session for #101 and patch the restart's side effects.

    Returns:
        The session folder and the cached issues to pass to the restart.
    """
    sessions_file = tmp_path / "sessions.json"
    monkeypatch.setattr(
        "mcp_coder.workflows.vscodeclaude.sessions.get_sessions_file_path",
        lambda: sessions_file,
    )
    monkeypatch.setattr(
        f"{MODULE}._get_configured_repos",
        lambda: {"owner/repo"} if configured else set(),
    )
    monkeypatch.setattr(
        f"{MODULE}.regenerate_session_files",
        lambda session, issue: tmp_path / "script.bat",
    )
    monkeypatch.setattr(
        f"{MODULE}.launch_vscode",
        _launch_fails if launch_error else (lambda *_args: 9999),
    )
    monkeypatch.setattr(
        f"{MODULE}._prepare_restart_branch", lambda *args, **kwargs: branch
    )
    patch_branch_cache(monkeypatch, MODULE)

    folder = tmp_path / "repo_101"
    folder.mkdir()
    if workspace_file:
        (tmp_path / "repo_101.code-workspace").write_text("{}")
    session = {
        "folder": str(folder),
        "repo": "owner/repo",
        "issue_number": 101,
        "status": STATUS,
        "vscode_pid": 1234,
        "started_at": "2024-01-22T10:30:00Z",
        "is_intervention": False,
    }
    sessions_file.write_text(json.dumps({"sessions": [session], "last_updated": ""}))
    cached = (
        issue if issue is not None else make_issue_data(number=101, labels=[STATUS])
    )
    return str(folder), {"owner/repo": {101: cached}}


@pytest.mark.parametrize(
    ("setup", "reason"),
    [
        ({"configured": False}, "repo owner/repo not in config"),
        ({"issue": make_issue_data(number=0, labels=[STATUS])}, "issue fetch failed"),
        (
            {"issue": make_issue_data(number=101, state="closed", labels=[STATUS])},
            "issue closed",
        ),
        (
            {"issue": make_issue_data(number=101, labels=["status-08:ready-pr"])},
            "status status-08:ready-pr needs no session",
        ),
        (
            {"issue": make_issue_data(number=101, labels=[STATUS, "blocked"])},
            "on hold: blocked",
        ),
        (
            {"branch": BranchPrepResult(False, "Dirty", None)},
            "branch check: Dirty",
        ),
        ({"workspace_file": False}, "workspace file missing"),
        ({"launch_error": True}, "launch failed: code.exe not found"),
    ],
    ids=[
        "repo_not_configured",
        "issue_fetch_failed",
        "issue_closed",
        "status_needs_no_session",
        "ignore_label",
        "branch_check",
        "workspace_file_missing",
        "launch_error",
    ],
)
def test_skip_reason_per_skip_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    setup: dict[str, Any],
    reason: str,
) -> None:
    """Each skip after the RESTART check records its reason, not an outcome."""
    folder, cached = _setup(tmp_path, monkeypatch, **setup)
    skips: dict[str, str] = {}
    outcomes: list[LaunchOutcome] = []

    result = restart_closed_sessions(
        {folder: make_assessment(folder)},
        cached,
        outcomes=outcomes,
        skip_reasons=skips,
    )

    assert result == []
    assert skips == {folder: reason}
    assert outcomes == []


def test_restarted_session_records_no_skip_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A relaunch leaves the sink empty."""
    folder, cached = _setup(tmp_path, monkeypatch)
    skips: dict[str, str] = {}

    result = restart_closed_sessions(
        {folder: make_assessment(folder)}, cached, skip_reasons=skips
    )

    assert len(result) == 1
    assert skips == {}


@pytest.mark.parametrize("action", [SessionAction.SKIP, SessionAction.HOLD])
def test_non_restart_decision_records_no_skip_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, action: SessionAction
) -> None:
    """Sessions that never reach the RESTART flow get no skip reason."""
    folder, cached = _setup(tmp_path, monkeypatch)
    skips: dict[str, str] = {}

    restart_closed_sessions(
        {folder: make_assessment(folder, action=action)}, cached, skip_reasons=skips
    )

    assert skips == {}


def _patch_fetch(monkeypatch: pytest.MonkeyPatch, issues: list[IssueData]) -> MagicMock:
    """Patch the individual fetch of an issue missing from the cache."""
    monkeypatch.setattr(f"{MODULE}.IssueManager", MagicMock())
    fetch = MagicMock(return_value=issues)
    monkeypatch.setattr(f"{MODULE}.get_all_cached_issues", fetch)
    return fetch


def test_issue_missing_from_cache_is_fetched_and_written_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A cache miss fetches the issue and replaces the repo's cache entry."""
    folder, _ = _setup(tmp_path, monkeypatch)
    issue_101 = make_issue_data(number=101, labels=[STATUS])
    issue_102 = make_issue_data(number=102, labels=[STATUS])
    fetch = _patch_fetch(monkeypatch, [issue_101, issue_102])
    cached: dict[str, dict[int, IssueData]] = {"owner/repo": {}}
    skips: dict[str, str] = {}

    result = restart_closed_sessions(
        {folder: make_assessment(folder)}, cached, skip_reasons=skips
    )

    assert len(result) == 1
    assert skips == {}
    assert cached["owner/repo"] == {101: issue_101, 102: issue_102}
    assert fetch.call_args.kwargs["additional_issues"] == [101]


def test_issue_missing_from_cache_and_not_found_is_skipped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A fetch without the issue skips the session but still writes back."""
    folder, _ = _setup(tmp_path, monkeypatch)
    launch = MagicMock(return_value=9999)
    monkeypatch.setattr(f"{MODULE}.launch_vscode", launch)
    issue_102 = make_issue_data(number=102, labels=[STATUS])
    _patch_fetch(monkeypatch, [issue_102])
    cached: dict[str, dict[int, IssueData]] = {"owner/repo": {}}
    skips: dict[str, str] = {}

    result = restart_closed_sessions(
        {folder: make_assessment(folder)}, cached, skip_reasons=skips
    )

    assert result == []
    assert skips == {folder: "issue fetch failed"}
    launch.assert_not_called()
    assert cached["owner/repo"] == {102: issue_102}


def test_session_without_assessment_is_left_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A session absent from the assessments is neither restarted nor recorded."""
    _, cached = _setup(tmp_path, monkeypatch)
    launch = MagicMock(return_value=9999)
    monkeypatch.setattr(f"{MODULE}.launch_vscode", launch)
    skips: dict[str, str] = {}
    outcomes: list[LaunchOutcome] = []

    result = restart_closed_sessions({}, cached, outcomes=outcomes, skip_reasons=skips)

    assert result == []
    assert skips == {}
    assert outcomes == []
    launch.assert_not_called()
