"""Unit tests for the GitHub read in tools/jenkins_watch_labels.py.

Every GitHub, config and Jenkins access is faked.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.utils.jenkins_operations import BuildInfo
from tests.tools.test_jenkins_watch_labels import labels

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

    monkeypatch.setattr(labels, "IssueManager", lambda repo_url: MagicMock())
    monkeypatch.setattr(labels, "get_all_cached_issues", get_all)
    monkeypatch.setattr(
        labels, "get_issue_cache_last_checked", lambda _repo_id: state["checked"]
    )
    monkeypatch.setattr(labels, "get_cache_refresh_minutes", lambda: 5)
    return state


def _check() -> Any:
    repo_id = labels.RepoIdentifier.from_repo_url(REPO_URL)
    return labels.GitHubCheck(43, REPO_URL, repo_id, JOB, utcnow=lambda: NOW)


def test_read_returns_labels_state_and_aware_updated_at(
    fake_cache: dict[str, Any],
) -> None:
    read = _check().read()
    assert read == labels.IssueRead(
        ["bug", "status-07:code-review"],
        False,
        datetime(2026, 11, 30, 11, 58, tzinfo=UTC),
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
    assert check.repo_id == labels.RepoIdentifier.from_repo_url(REPO_URL)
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


def _build(duration_ms: int | None) -> BuildInfo:
    return BuildInfo(
        JOB, "Windows-Agents", "Executor", 1, "success", NOW, duration_ms, "u"
    )


def test_build_end() -> None:
    assert labels.build_end(_build(90_000)) == NOW + timedelta(seconds=90)
    assert labels.build_end(_build(None)) is None


def _read(updated_at: datetime | None) -> Any:
    return labels.IssueRead(["bug", "status-07:code-review"], False, updated_at)


LOG = "status-06:implementing"
READ = ["status-07:code-review"]


@pytest.mark.parametrize(
    ("log_label", "log_end", "read", "expected"),
    [
        (LOG, NOW, None, [LOG]),
        (None, NOW, None, None),
        (None, NOW, _read(NOW), READ),
        (LOG, labels.build_end(_build(None)), _read(NOW), READ),
        (LOG, NOW, _read(NOW + timedelta(seconds=1)), READ),
        (LOG, NOW, _read(NOW - timedelta(seconds=1)), [LOG]),
        (LOG, NOW, _read(None), [LOG]),
    ],
)
def test_current_status(
    log_label: str | None, log_end: datetime | None, read: Any, expected: Any
) -> None:
    assert labels.current_status(log_label, log_end, read) == expected
