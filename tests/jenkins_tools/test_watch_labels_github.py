"""Unit tests for the GitHub read in mcp_coder.jenkins_tools.watch_labels.

Every GitHub, config and Jenkins access is faked.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.jenkins_operations.console_log import IssueRead
from mcp_coder.jenkins_tools import watch_labels as labels
from mcp_coder.mcp_workspace_github import RepoIdentifier

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
REPO_URL = "https://github.com/owner/repo"
JOB = "Windows-Agents/Executor"


def _issue(**fields: Any) -> dict[str, Any]:
    issue = {
        "number": 43,
        "state": "open",
        "labels": ["bug", "status-07:code-review"],
        "updated_at": "2026-11-30T11:58:00Z",
    }
    issue.update(fields)
    return issue


@pytest.fixture(name="fake_cache")
def fixture_fake_cache(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {
        "issues": [_issue()],
        "checked": NOW - timedelta(minutes=1),
    }

    def get_all(_repo_id: Any, _manager: Any, **kwargs: Any) -> list[dict[str, Any]]:
        state["kwargs"] = kwargs
        error: Exception | None = state.get("error")
        if error is not None:
            raise error
        return list(state["issues"])

    state["get_all"] = get_all
    monkeypatch.setattr(labels, "IssueManager", lambda repo_url: MagicMock())
    monkeypatch.setattr(labels, "get_all_cached_issues", get_all)
    monkeypatch.setattr(
        labels, "get_issue_cache_last_checked", lambda _repo_id: state["checked"]
    )
    monkeypatch.setattr(labels, "get_cache_refresh_minutes", lambda: 5)
    return state


def _check() -> Any:
    repo_id = RepoIdentifier.from_repo_url(REPO_URL)
    return labels.GitHubCheck(43, REPO_URL, repo_id, JOB, utcnow=lambda: NOW)


def test_read_returns_labels_state_and_aware_updated_at(
    fake_cache: dict[str, Any],
) -> None:
    read = _check().read()
    assert read == IssueRead(
        ["bug", "status-07:code-review"],
        False,
        datetime(2026, 11, 30, 11, 58, tzinfo=UTC),
        read_at=NOW - timedelta(minutes=1),
    )
    assert fake_cache["kwargs"] == {
        "additional_issues": [43],
        "cache_refresh_minutes": 5,
    }


def test_read_closed_issue(fake_cache: dict[str, Any]) -> None:
    fake_cache["issues"] = [_issue(state="closed", updated_at=None)]
    read = _check().read()
    assert read.closed is True
    assert read.updated_at is None


def test_read_naive_updated_at_counts_as_utc(fake_cache: dict[str, Any]) -> None:
    fake_cache["issues"] = [_issue(updated_at="2026-11-30T11:58:00")]
    assert _check().read().updated_at == datetime(2026, 11, 30, 11, 58, tzinfo=UTC)


@pytest.mark.parametrize(
    "change",
    [
        {"checked": NOW - timedelta(minutes=3)},
        {"checked": None},
        {"error": RuntimeError("API rate limit exceeded")},
        {"issues": [_issue(number=44)]},
        {"issues": [_issue(updated_at="not-a-date")]},
        {"issues": [{"number": 43}]},
    ],
)
def test_read_failures_raise_github_read_error(
    fake_cache: dict[str, Any], change: dict[str, Any]
) -> None:
    fake_cache.update(change)
    with pytest.raises(labels.GitHubReadError):
        _check().read()


@pytest.fixture(name="fake_setup")
def fixture_fake_setup(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {
        "config": {"repo_url": REPO_URL, "executor_job_path": JOB},
        "token": "t0ken",
        "context": [],
    }
    monkeypatch.setattr(labels, "load_repo_config", lambda _repo: state["config"])
    monkeypatch.setattr(labels, "get_github_token", lambda: state["token"])
    monkeypatch.setattr(labels, "set_traffic_log_context", state["context"].append)
    return state


def test_github_setup_without_issue(fake_setup: dict[str, Any]) -> None:
    assert labels.github_setup(None, "mcp_coder") == (None, None)


@pytest.mark.parametrize(
    ("change", "repo", "note"),
    [
        ({}, None, "--issue without --repo"),
        (
            {"config": {"repo_url": None, "executor_job_path": JOB}},
            "r",
            "has no repo_url",
        ),
        (
            {"config": {"repo_url": REPO_URL, "executor_job_path": ""}},
            "r",
            "has no repo_url",
        ),
        (
            {"config": {"repo_url": "nope", "executor_job_path": JOB}},
            "r",
            "invalid repo_url",
        ),
        ({"token": None}, "r", "no GitHub token"),
    ],
)
def test_github_setup_notes(
    fake_setup: dict[str, Any], change: dict[str, Any], repo: str | None, note: str
) -> None:
    fake_setup.update(change)
    check, message = labels.github_setup(43, repo)
    assert check is None
    assert message is not None and message.startswith("note: ") and note in message
    assert not fake_setup["context"]


def test_github_setup_returns_a_check(fake_setup: dict[str, Any]) -> None:
    check, note = labels.github_setup(43, "mcp_coder")
    assert note is None
    assert (check.issue, check.repo_url, check.executor_job) == (43, REPO_URL, JOB)
    assert check.repo_id == RepoIdentifier.from_repo_url(REPO_URL)
    assert fake_setup["context"] == ["jenkins_watch"]


@pytest.mark.parametrize(("waiting", "expected"), [(MagicMock(), True), (None, False)])
def test_waiting_build(
    monkeypatch: pytest.MonkeyPatch, waiting: Any, expected: bool
) -> None:
    calls: list[tuple[Any, str]] = []

    def find(client: Any, job: str) -> Any:
        calls.append((client, job))
        return waiting

    monkeypatch.setattr(labels, "find_waiting_build", find)
    client = MagicMock()
    assert _check().waiting_build(client) is expected
    assert calls == [(client, JOB)]


def _read_issues(issues: list[int]) -> Any:
    repo_id = RepoIdentifier.from_repo_url(REPO_URL)
    return labels.read_issues(repo_id, REPO_URL, issues, utcnow=lambda: NOW)


def test_read_issues_reads_several_issues_in_one_call(
    fake_cache: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[dict[str, Any]] = []
    fake_cache["issues"] = [
        _issue(),
        _issue(number=44, state="closed", labels=["status-10:pr-created"]),
    ]
    get_all = fake_cache["get_all"]

    def counting(repo_id: Any, manager: Any, **kwargs: Any) -> Any:
        calls.append(kwargs)
        return get_all(repo_id, manager, **kwargs)

    monkeypatch.setattr(labels, "get_all_cached_issues", counting)
    result = _read_issues([43, 44]).reads
    assert calls == [{"additional_issues": [43, 44], "cache_refresh_minutes": 5}]
    assert list(result) == [43, 44]
    assert result[43] == IssueRead(
        ["bug", "status-07:code-review"],
        False,
        datetime(2026, 11, 30, 11, 58, tzinfo=UTC),
        read_at=NOW - timedelta(minutes=1),
    )
    assert result[44] == IssueRead(
        ["status-10:pr-created"],
        True,
        datetime(2026, 11, 30, 11, 58, tzinfo=UTC),
        read_at=NOW - timedelta(minutes=1),
    )


def test_read_issues_read_at_is_the_cache_last_check(
    fake_cache: dict[str, Any],
) -> None:
    checked = NOW - timedelta(seconds=30)
    fake_cache["checked"] = checked
    result = _read_issues([43]).reads
    assert result[43] is not None
    assert result[43].read_at == checked


def test_read_issues_keeps_the_raw_cache_and_its_last_check(
    fake_cache: dict[str, Any],
) -> None:
    checked = NOW - timedelta(seconds=20)
    fake_cache["checked"] = checked
    other = _issue(number=50, labels=["status-01:created"])
    fake_cache["issues"] = [_issue(), other]
    found = _read_issues([43])
    assert list(found.reads) == [43]
    assert found.cached == [_issue(), other]
    assert found.read_at == checked


def test_check_read_carries_read_at(fake_cache: dict[str, Any]) -> None:
    checked = NOW - timedelta(seconds=45)
    fake_cache["checked"] = checked
    assert _check().read().read_at == checked


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({}, False),
        ({"blocked_by_open": None}, False),
        ({"blocked_by_open": 0}, False),
        ({"blocked_by_open": 2}, True),
    ],
)
def test_read_issues_dependency_blocked(
    fake_cache: dict[str, Any], fields: dict[str, Any], expected: bool
) -> None:
    fake_cache["issues"] = [_issue(**fields)]
    assert _read_issues([43]).reads[43].dependency_blocked is expected


def test_read_issues_missing_issue_is_none(fake_cache: dict[str, Any]) -> None:
    result = _read_issues([44, 43]).reads
    assert list(result) == [44, 43]
    assert result[44] is None
    assert result[43] is not None
    assert result[43].names == ["bug", "status-07:code-review"]


@pytest.mark.parametrize(
    "change",
    [
        {"checked": NOW - timedelta(minutes=3)},
        {"checked": None},
        {"error": RuntimeError("API rate limit exceeded")},
        {"error": RuntimeError()},
        {"issues": [_issue(), _issue(number=44, updated_at="not-a-date")]},
        {"issues": [_issue(), {"number": 44}]},
    ],
)
def test_read_issues_failures_raise_github_read_error(
    fake_cache: dict[str, Any], change: dict[str, Any]
) -> None:
    fake_cache.update(change)
    with pytest.raises(labels.GitHubReadError):
        _read_issues([43, 44])


def test_check_read_missing_issue_names_the_cache(
    fake_cache: dict[str, Any],
) -> None:
    fake_cache["issues"] = [_issue(number=44)]
    with pytest.raises(labels.GitHubReadError, match="not in the issue cache"):
        _check().read()
