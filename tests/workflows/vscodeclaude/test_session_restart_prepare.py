"""Tests for the preparation and result steps of ``restart_closed_sessions``.

A failed preparation step skips the session without opening VS Code; a rate
limit in any step stops the run; a window opened whose session is not stored
is reported as not saved.
"""

import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple
from unittest.mock import MagicMock, Mock

import pytest

from mcp_coder.mcp_workspace_github import (
    GithubException,
    GitHubRateLimitError,
    IssueData,
)
from mcp_coder.workflows.vscodeclaude.session_restart import (
    BranchPrepResult,
    restart_closed_sessions,
)
from mcp_coder.workflows.vscodeclaude.sessions import load_sessions, remove_session
from mcp_coder.workflows.vscodeclaude.types import LaunchOutcome, VSCodeClaudeSession
from tests.github_factories import make_issue_data
from tests.workflows.vscodeclaude.conftest import make_assessment, patch_branch_cache

MODULE = "mcp_coder.workflows.vscodeclaude.session_restart"
STORED_STATUS = "status-01:created"
STATUS = "status-04:plan-review"
BRANCH_OK = BranchPrepResult(True, None, None)
CACHE_LOAD = "BranchLookupCache.load"
NOT_SAVED = "window opened, session not saved"


class _Env(NamedTuple):
    """What a test needs after the setup."""

    folders: list[str]
    cached: dict[str, dict[int, IssueData]]
    issues: list[IssueData]
    cache: MagicMock
    launch: MagicMock
    tmp_path: Path


def _rate_limit() -> GithubException:
    return GithubException(
        403,
        {"message": "API rate limit exceeded"},
        headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1900000000"},
    )


def _setup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    sessions: tuple[tuple[str, int], ...] = (("owner/a", 100),),
    *,
    cache_empty: bool = False,
    branch: BranchPrepResult = BRANCH_OK,
) -> _Env:
    """Store closed sessions and patch the restart's side effects.

    The stored status differs from the issue's, so the status update runs.
    With ``cache_empty`` the repos' cache entries are empty, so each issue is
    fetched individually.
    """
    sessions_file = tmp_path / "sessions.json"
    monkeypatch.setattr(
        "mcp_coder.workflows.vscodeclaude.sessions.get_sessions_file_path",
        lambda: sessions_file,
    )
    monkeypatch.setattr(
        f"{MODULE}._get_configured_repos", lambda: {repo for repo, _ in sessions}
    )
    monkeypatch.setattr(
        f"{MODULE}.regenerate_session_files",
        MagicMock(return_value=tmp_path / "script.bat"),
    )
    launch = MagicMock(return_value=9999)
    monkeypatch.setattr(f"{MODULE}.launch_vscode", launch)
    monkeypatch.setattr(
        f"{MODULE}._prepare_restart_branch", lambda *args, **kwargs: branch
    )
    monkeypatch.setattr(f"{MODULE}.IssueManager", MagicMock())
    cache = patch_branch_cache(monkeypatch, MODULE)

    folders: list[str] = []
    stored: list[dict[str, Any]] = []
    issues: list[IssueData] = []
    cached: dict[str, dict[int, IssueData]] = {}
    for repo, number in sessions:
        folder = tmp_path / f"repo_{number}"
        folder.mkdir()
        (tmp_path / f"repo_{number}.code-workspace").write_text("{}")
        folders.append(str(folder))
        stored.append(
            {
                "folder": str(folder),
                "repo": repo,
                "issue_number": number,
                "status": STORED_STATUS,
                "vscode_pid": 1234,
                "started_at": "2024-01-22T10:30:00Z",
                "is_intervention": False,
            }
        )
        issue = make_issue_data(number=number, labels=[STATUS])
        issues.append(issue)
        cached[repo] = {} if cache_empty else {number: issue}
    sessions_file.write_text(json.dumps({"sessions": stored, "last_updated": ""}))
    return _Env(folders, cached, issues, cache, launch, tmp_path)


def _install(
    monkeypatch: pytest.MonkeyPatch, env: _Env, target: str, side_effect: Any
) -> None:
    """Make ``target`` (a name in the restart module, or the cache load) act."""
    if target == CACHE_LOAD:
        env.cache.cache_cls.load.side_effect = side_effect
    else:
        monkeypatch.setattr(f"{MODULE}.{target}", Mock(side_effect=side_effect))


# target, its normal value, skip reason, warning text, branch caches saved
# when the second session's target hits the rate limit.
PREPARATION_STEPS = [
    pytest.param(
        "get_all_cached_issues",
        lambda env: [env.issues[0]],
        "issue fetch failed",
        "Failed to fetch issue",
        1,
        id="issue_fetch",
    ),
    pytest.param(
        "ignore_reason",
        lambda env: None,
        "restart preparation failed: boom",
        "restart preparation failed",
        1,
        id="issue_check",
    ),
    pytest.param(
        "update_session_status",
        lambda env: True,
        "status update failed: boom",
        "status update failed",
        1,
        id="status_update",
    ),
    pytest.param(
        CACHE_LOAD,
        lambda env: env.cache,
        "branch check failed: boom",
        "branch check failed",
        1,
        id="branch_cache",
    ),
    pytest.param(
        "_prepare_restart_branch",
        lambda env: BRANCH_OK,
        "branch check failed: boom",
        "branch check failed",
        2,
        id="branch_prep",
    ),
    pytest.param(
        "regenerate_session_files",
        lambda env: env.tmp_path / "script.bat",
        "session files not updated: boom",
        "session files not updated",
        2,
        id="file_rewrite",
    ),
]


@pytest.mark.parametrize(
    ("target", "normal", "reason", "log_text", "saves"), PREPARATION_STEPS
)
def test_preparation_failure_skips_without_launch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    target: str,
    normal: Callable[[_Env], Any],
    reason: str,
    log_text: str,
    saves: int,
) -> None:
    """An error in a preparation step skips the session and opens no window."""
    del normal, saves
    env = _setup(tmp_path, monkeypatch, cache_empty=target == "get_all_cached_issues")
    _install(monkeypatch, env, target, RuntimeError("boom"))
    folder = env.folders[0]
    skips: dict[str, str] = {}

    with caplog.at_level(logging.WARNING):
        result = restart_closed_sessions(
            {folder: make_assessment(folder)}, env.cached, skip_reasons=skips
        )

    assert result == []
    assert skips == {folder: reason}
    env.launch.assert_not_called()
    assert any(
        r.levelno == logging.WARNING and log_text in r.getMessage()
        for r in caplog.records
    )


@pytest.mark.parametrize(
    ("target", "normal", "reason", "log_text", "saves"), PREPARATION_STEPS
)
def test_rate_limit_in_each_preparation_step_propagates(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    target: str,
    normal: Callable[[_Env], Any],
    reason: str,
    log_text: str,
    saves: int,
) -> None:
    """A rate limit stops the run, keeps the earlier restart and saves caches."""
    del reason, log_text
    env = _setup(
        tmp_path,
        monkeypatch,
        (("owner/a", 100), ("owner/b", 101)),
        cache_empty=target == "get_all_cached_issues",
    )
    _install(monkeypatch, env, target, [normal(env), _rate_limit()])
    restarted: list[VSCodeClaudeSession] = []

    with pytest.raises(GitHubRateLimitError):
        restart_closed_sessions(
            {f: make_assessment(f) for f in env.folders},
            env.cached,
            restarted=restarted,
        )

    assert [s["issue_number"] for s in restarted] == [100]
    env.launch.assert_called_once()
    assert env.cache.save.call_count == saves


def test_status_is_stored_before_the_branch_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A skipped branch check leaves the issue's status in the store."""
    env = _setup(tmp_path, monkeypatch, branch=BranchPrepResult(False, "Dirty", None))
    folder = env.folders[0]
    skips: dict[str, str] = {}

    restart_closed_sessions(
        {folder: make_assessment(folder)}, env.cached, skip_reasons=skips
    )

    assert skips == {folder: "branch check: Dirty"}
    assert load_sessions()["sessions"][0]["status"] == STATUS


def test_restart_pid_failure_reports_session_not_saved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A PID that cannot be stored after the launch skips as not saved."""
    env = _setup(tmp_path, monkeypatch)
    monkeypatch.setattr(
        f"{MODULE}.update_session_pid", Mock(side_effect=OSError("disk full"))
    )
    folder = env.folders[0]
    skips: dict[str, str] = {}
    restarted: list[VSCodeClaudeSession] = []

    restart_closed_sessions(
        {folder: make_assessment(folder)},
        env.cached,
        restarted=restarted,
        skip_reasons=skips,
    )

    assert skips == {folder: NOT_SAVED}
    env.launch.assert_called_once()
    assert restarted == []


def _remove_on_pid_update(folder: str, *_args: Any, **_kwargs: Any) -> None:
    remove_session(folder)


@pytest.mark.parametrize("reload_fault", ["session_gone", "load_error"])
def test_restart_reload_failure_reports_session_not_saved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reload_fault: str
) -> None:
    """A session missing or unreadable after the launch skips as not saved."""
    env = _setup(tmp_path, monkeypatch)
    if reload_fault == "session_gone":
        monkeypatch.setattr(f"{MODULE}.update_session_pid", _remove_on_pid_update)
    else:
        monkeypatch.setattr(
            f"{MODULE}.load_sessions",
            Mock(side_effect=[load_sessions(), OSError("read failed")]),
        )
    folder = env.folders[0]
    skips: dict[str, str] = {}
    restarted: list[VSCodeClaudeSession] = []
    outcomes: list[LaunchOutcome] = []

    restart_closed_sessions(
        {folder: make_assessment(folder)},
        env.cached,
        restarted=restarted,
        outcomes=outcomes,
        skip_reasons=skips,
    )

    assert skips == {folder: NOT_SAVED}
    env.launch.assert_called_once()
    assert restarted == []
    assert not any(o.kind == "restarted" for o in outcomes)
