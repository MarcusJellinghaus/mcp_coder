"""Which cached issues check_pr_health checks.

Selection: open, ``status-10:pr-created`` label, no ``ignore_labels`` label,
no open native blocker — regardless of assignee and other ``status-*`` labels.
"Checked" means the issue's branch is looked up.
"""

from typing import Any

import pytest

from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.pr_health.checks import check_pr_health
from tests.github_factories import BLOCKER_CASES, make_issue_data
from tests.workflows.pr_health.test_checks import REPO_CONFIG, _make_pr_issue, _setup


def _checked(monkeypatch: pytest.MonkeyPatch, issue: IssueData) -> bool:
    _, branch_cache, _, _ = _setup(monkeypatch)
    check_pr_health("test-repo", REPO_CONFIG, [issue])
    return any(call.args == (issue,) for call in branch_cache.lookup.call_args_list)


class TestCheckPrHealthSelection:
    """Selection of status-10 issues from the cached issue list."""

    def test_unassigned_issue_is_checked(self, monkeypatch: pytest.MonkeyPatch) -> None:
        issue = _make_pr_issue(1)
        issue["assignees"] = []

        assert _checked(monkeypatch, issue)

    def test_issue_with_other_status_label_is_checked(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        issue = _make_pr_issue(2, labels=["status-10:pr-created", "status-08:ready-pr"])

        assert _checked(monkeypatch, issue)

    def test_closed_issue_is_not_checked(self, monkeypatch: pytest.MonkeyPatch) -> None:
        issue = _make_pr_issue(3)
        issue["state"] = "closed"

        assert not _checked(monkeypatch, issue)

    def test_issue_with_ignore_label_is_not_checked(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        issue = _make_pr_issue(4, labels=["status-10:pr-created", "blocked"])

        assert not _checked(monkeypatch, issue)

    def test_issue_with_ignore_label_in_other_case_is_not_checked(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        issue = _make_pr_issue(5, labels=["status-10:pr-created", "Blocked"])

        assert not _checked(monkeypatch, issue)

    @pytest.mark.parametrize(("extra_labels", "fields", "reason"), BLOCKER_CASES)
    def test_issue_with_ignore_label_or_open_native_blocker_is_not_checked(
        self,
        monkeypatch: pytest.MonkeyPatch,
        extra_labels: list[str],
        fields: dict[str, Any],
        reason: str | None,
    ) -> None:
        issue = make_issue_data(
            number=6,
            title="PR Created Issue",
            labels=["status-10:pr-created", *extra_labels],
            assignees=["testuser"],
            **fields,
        )

        assert _checked(monkeypatch, issue) is (reason is None)
