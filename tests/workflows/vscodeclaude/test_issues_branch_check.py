from typing import Any
from unittest.mock import Mock

import pytest

from mcp_coder.mcp_workspace_github import (
    BranchLookup,
    BranchLookupError,
    IssueData,
)
from mcp_coder.workflows.vscodeclaude.issues import (
    build_eligible_issues_with_branch_check,
)
from tests.github_factories import make_issue_data
from tests.workflows.vscodeclaude.conftest import patch_branch_cache

ISSUES = "mcp_coder.workflows.vscodeclaude.issues"


def _patch_repos(monkeypatch: pytest.MonkeyPatch, repos: dict[str, str]) -> Mock:
    """Configure ``repos`` (config name -> GitHub repo name) for user "testuser".

    Returns:
        The mock standing in for the ``IssueManager`` class.
    """
    config = {
        "coordinator": {
            "repos": {
                name: {"repo_url": f"https://github.com/owner/{repo}.git"}
                for name, repo in repos.items()
            }
        }
    }
    issue_manager_cls = Mock()
    monkeypatch.setattr(f"{ISSUES}.load_config", lambda: config)
    monkeypatch.setattr(f"{ISSUES}.get_github_username", lambda: "testuser")
    monkeypatch.setattr(f"{ISSUES}.IssueManager", issue_manager_cls)
    return issue_manager_cls


def _cache(
    repo_full_name: str, number: int, status: str
) -> dict[str, dict[int, IssueData]]:
    """Issue cache holding one issue assigned to "testuser".

    Returns:
        ``repo_full_name`` -> ``{number: issue}``.
    """
    issue = make_issue_data(number=number, labels=[status], assignees=["testuser"])
    return {repo_full_name: {number: issue}}


class TestBuildEligibleIssuesWithBranchCheck:
    """Tests for build_eligible_issues_with_branch_check()."""

    def test_returns_empty_for_no_repos(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Empty repo list returns empty results."""
        _patch_repos(monkeypatch, {})

        eligible_issues, issues_without_branch = (
            build_eligible_issues_with_branch_check([], {})
        )

        assert eligible_issues == []
        assert issues_without_branch == set()

    def test_returns_eligible_issues(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Returns the eligible issues of a repo from the cache."""
        _patch_repos(monkeypatch, {"test-repo": "repo"})
        patch_branch_cache(monkeypatch, ISSUES)

        eligible_issues, issues_without_branch = (
            build_eligible_issues_with_branch_check(
                ["test-repo"], _cache("owner/repo", 1, "status-01:created")
            )
        )

        assert len(eligible_issues) == 1
        assert eligible_issues[0][0] == "owner/repo"
        assert eligible_issues[0][1]["number"] == 1
        assert issues_without_branch == set()

    def test_repo_missing_from_cache_has_no_issues_and_fetches_nothing(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A configured repo the cache lacks yields nothing; no issue is fetched."""
        issue_manager_cls = _patch_repos(monkeypatch, {"test-repo": "repo"})
        branch_cache = patch_branch_cache(monkeypatch, ISSUES)

        eligible_issues, issues_without_branch = (
            build_eligible_issues_with_branch_check(
                ["test-repo"], _cache("owner/other", 1, "status-01:created")
            )
        )

        assert eligible_issues == []
        assert issues_without_branch == set()
        assert issue_manager_cls.mock_calls == []
        branch_cache.lookup.assert_not_called()

    @pytest.mark.parametrize(
        "status", ["status-04:plan-review", "status-07:code-review"]
    )
    def test_identifies_issue_without_required_branch(
        self, monkeypatch: pytest.MonkeyPatch, status: str
    ) -> None:
        """A status requiring a branch without a linked one adds the issue to the set."""
        _patch_repos(monkeypatch, {"test-repo": "repo"})
        patch_branch_cache(monkeypatch, ISSUES)

        eligible_issues, issues_without_branch = (
            build_eligible_issues_with_branch_check(
                ["test-repo"], _cache("owner/repo", 2, status)
            )
        )

        assert len(eligible_issues) == 1
        assert issues_without_branch == {("owner/repo", 2)}

    def test_handles_multiple_branches(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Issues with multiple linked branches (ambiguous lookup) added to set."""
        _patch_repos(monkeypatch, {"test-repo": "repo"})
        branch_cache = patch_branch_cache(monkeypatch, ISSUES)
        branch_cache.lookup.return_value = BranchLookup("ambiguous")

        eligible_issues, issues_without_branch = (
            build_eligible_issues_with_branch_check(
                ["test-repo"], _cache("owner/repo", 3, "status-04:plan-review")
            )
        )

        assert len(eligible_issues) == 1
        assert ("owner/repo", 3) in issues_without_branch

    def test_status_01_without_branch_not_in_set(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """status-01 issues without branch NOT added to set."""
        _patch_repos(monkeypatch, {"test-repo": "repo"})
        patch_branch_cache(monkeypatch, ISSUES)

        eligible_issues, issues_without_branch = (
            build_eligible_issues_with_branch_check(
                ["test-repo"], _cache("owner/repo", 4, "status-01:created")
            )
        )

        assert len(eligible_issues) == 1
        assert issues_without_branch == set()

    def test_continues_on_repo_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Continues processing if one repo fails."""
        _patch_repos(monkeypatch, {"bad-repo": "bad", "good-repo": "good"})
        patch_branch_cache(monkeypatch, ISSUES)
        bad_issues: Any = Mock(values=Mock(side_effect=RuntimeError("broken")))
        cached = _cache("owner/good", 5, "status-01:created")
        cached["owner/bad"] = bad_issues

        eligible_issues, _ = build_eligible_issues_with_branch_check(
            ["bad-repo", "good-repo"], cached
        )

        assert [(repo, issue["number"]) for repo, issue in eligible_issues] == [
            ("owner/good", 5)
        ]


class TestBuildEligibleIssuesBranchCache:
    """build_eligible_issues_with_branch_check uses one BranchLookupCache per repo."""

    def _patch(self, monkeypatch: pytest.MonkeyPatch, repos: list[str]) -> Mock:
        _patch_repos(monkeypatch, {name: name for name in repos})
        return patch_branch_cache(monkeypatch, ISSUES, branch="1-fix")

    @staticmethod
    def _cached(
        repo_issues: dict[str, list[int]],
    ) -> dict[str, dict[int, IssueData]]:
        return {
            f"owner/{repo}": {
                n: make_issue_data(
                    number=n, labels=["status-04:plan-review"], assignees=["testuser"]
                )
                for n in numbers
            }
            for repo, numbers in repo_issues.items()
        }

    def test_lookup_error_treated_as_no_branch_and_continues(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        branch_cache = self._patch(monkeypatch, ["one"])
        branch_cache.lookup.side_effect = [
            BranchLookupError("boom"),
            BranchLookup("found", "2-fix"),
        ]

        eligible, without_branch = build_eligible_issues_with_branch_check(
            ["one"], cached_issues_by_repo=self._cached({"one": [1, 2]})
        )

        assert [issue["number"] for _, issue in eligible] == [1, 2]
        assert without_branch == {("owner/one", 1)}
        branch_cache.save.assert_called_once_with()

    def test_one_cache_and_one_save_per_repo(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        branch_cache = self._patch(monkeypatch, ["one", "two"])

        build_eligible_issues_with_branch_check(
            ["one", "two"],
            cached_issues_by_repo=self._cached({"one": [1, 2], "two": [3]}),
        )

        assert branch_cache.cache_cls.load.call_count == 2
        assert branch_cache.lookup.call_count == 3
        assert branch_cache.save.call_count == 2
