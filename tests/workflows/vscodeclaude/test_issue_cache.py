"""Tests for the vscodeclaude issue-cache builder."""

from unittest.mock import MagicMock

import pytest

from mcp_coder.mcp_workspace_github import GitHubRateLimitError
from mcp_coder.workflows.vscodeclaude.issue_cache import build_cached_issues_by_repo
from tests.workflows.vscodeclaude.test_cycle import _rest_rate_limit, _session

_MOD = "mcp_coder.workflows.vscodeclaude.issue_cache"


class TestBuildCachedIssuesRateLimit:
    """build_cached_issues_by_repo stops on the first rate limit."""

    def test_limit_propagates_and_skips_next_repo(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            f"{_MOD}.load_repo_config",
            lambda name: {"repo_url": f"https://github.com/owner/{name}"},
        )
        monkeypatch.setattr(f"{_MOD}.IssueManager", MagicMock())
        get_all = MagicMock(side_effect=_rest_rate_limit())
        monkeypatch.setattr(f"{_MOD}.get_all_cached_issues", get_all)

        with pytest.raises(GitHubRateLimitError):
            build_cached_issues_by_repo(["repo1", "repo2"])

        assert get_all.call_count == 1

    def test_other_error_is_swallowed_per_repo(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            f"{_MOD}.load_repo_config",
            lambda name: {"repo_url": f"https://github.com/owner/{name}"},
        )
        monkeypatch.setattr(f"{_MOD}.IssueManager", MagicMock())
        get_all = MagicMock(side_effect=RuntimeError("boom"))
        monkeypatch.setattr(f"{_MOD}.get_all_cached_issues", get_all)

        cached, failed = build_cached_issues_by_repo(["repo1", "repo2"])

        assert cached == {}
        assert failed == {"owner/repo1", "owner/repo2"}
        assert get_all.call_count == 2


class TestBuildCachedIssuesForceRefresh:
    """build_cached_issues_by_repo passes force_refresh to the cache."""

    @pytest.fixture
    def get_all(self, monkeypatch: pytest.MonkeyPatch) -> MagicMock:
        monkeypatch.setattr(
            f"{_MOD}.load_repo_config",
            lambda name: {"repo_url": f"https://github.com/owner/{name}"},
        )
        monkeypatch.setattr(f"{_MOD}.IssueManager", MagicMock())
        mock = MagicMock(return_value=[])
        monkeypatch.setattr(f"{_MOD}.get_all_cached_issues", mock)
        return mock

    def test_force_refresh_true_is_passed(self, get_all: MagicMock) -> None:
        build_cached_issues_by_repo(["repo1"], force_refresh=True)

        get_all.assert_called_once()
        assert get_all.call_args.kwargs["force_refresh"] is True

    def test_default_is_false(self, get_all: MagicMock) -> None:
        build_cached_issues_by_repo(["repo1"])

        get_all.assert_called_once()
        assert get_all.call_args.kwargs["force_refresh"] is False


class TestBuildCachedIssuesExtraIssues:
    """build_cached_issues_by_repo passes extra_issues as additional_issues."""

    @pytest.fixture
    def get_all(self, monkeypatch: pytest.MonkeyPatch) -> MagicMock:
        monkeypatch.setattr(
            f"{_MOD}.load_repo_config",
            lambda name: {"repo_url": f"https://github.com/owner/{name}"},
        )
        monkeypatch.setattr(f"{_MOD}.IssueManager", MagicMock())
        mock = MagicMock(return_value=[])
        monkeypatch.setattr(f"{_MOD}.get_all_cached_issues", mock)
        return mock

    def test_extras_without_sessions(self, get_all: MagicMock) -> None:
        build_cached_issues_by_repo(["repo1"], extra_issues={"owner/repo1": [5, 6]})

        assert get_all.call_args.kwargs["additional_issues"] == [5, 6]

    def test_sessions_first_then_extras_without_duplicates(
        self, get_all: MagicMock
    ) -> None:
        sessions = [
            _session("owner/repo1", 3, "/tmp/a"),
            _session("owner/repo1", 5, "/tmp/b"),
        ]

        build_cached_issues_by_repo(
            ["repo1"], sessions, extra_issues={"owner/repo1": [5, 6, 3]}
        )

        assert get_all.call_args.kwargs["additional_issues"] == [3, 5, 6]

    def test_extra_for_another_repo_is_not_passed(self, get_all: MagicMock) -> None:
        build_cached_issues_by_repo(["repo1"], extra_issues={"owner/repo2": [5]})

        assert get_all.call_args.kwargs["additional_issues"] is None

    def test_no_extras_no_sessions_is_none(self, get_all: MagicMock) -> None:
        build_cached_issues_by_repo(["repo1"])

        assert get_all.call_args.kwargs["additional_issues"] is None
