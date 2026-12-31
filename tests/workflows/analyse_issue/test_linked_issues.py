"""Tests for reading the linked issues in the analyse-issue workflow."""

import logging
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.mcp_workspace_github import BodyTrust, BodyTrustResult, IssueData
from mcp_coder.workflow_utils.runtime import RunContext
from mcp_coder.workflows.analyse_issue import steps

from ._helpers import FULL_NAME, ISSUE_NUMBER, SECRET, _issue


def _ref(repo: str, number: int) -> MagicMock:
    ref = MagicMock()
    ref.repo_full_name = repo
    ref.number = number
    return ref


def _linked_reader(issues: dict[int, IssueData | Exception | None]) -> Any:
    def read(number: int) -> IssueData | None:
        value = issues[number]
        if isinstance(value, Exception):
            raise value
        return value

    return read


class TestReadLinkedIssues:
    def test_order_and_cross_repo_skipped(
        self, run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        issue = _issue(
            body="See #3 and other/repo#9 and #42 and #3.",
            parent={"repo": "owner/repo", "number": 1},
        )
        manager.list_dependencies.return_value = [
            _ref("someone/else", 8),
            _ref("OWNER/REPO", 2),
        ]
        manager.find_issue.side_effect = _linked_reader(
            {n: _issue(number=n, title=f"T{n}", body=f"B{n}") for n in (1, 2, 3)}
        )

        linked = steps.read_linked_issues(run, issue)

        manager.list_dependencies.assert_called_once_with(
            FULL_NAME, ISSUE_NUMBER, "blocked_by"
        )
        assert linked == steps.LinkedIssues(
            texts=["#1 T1\nB1", "#2 T2\nB2", "#3 T3\nB3"],
            unreadable=[],
            unlisted=[],
            blockers_unreadable=False,
        )

    def test_cross_repo_parent_skipped(
        self, run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        issue = _issue(body="", parent={"repo": "other/repo", "number": 1})

        linked = steps.read_linked_issues(run, issue)

        assert linked.texts == []
        manager.find_issue.assert_not_called()

    def test_cap_and_unlisted(
        self, run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        numbers = list(range(100, 108))
        issue = _issue(body=" ".join(f"#{n}" for n in numbers))
        manager.find_issue.side_effect = _linked_reader(
            {n: _issue(number=n, title="T", body="B") for n in numbers}
        )

        linked = steps.read_linked_issues(run, issue)

        assert len(linked.texts) == steps.MAX_LINKED_ISSUES
        assert linked.unlisted == numbers[steps.MAX_LINKED_ISSUES :]
        assert manager.find_issue.call_count == steps.MAX_LINKED_ISSUES

    def test_unreadable_and_untrusted(
        self, run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        issue = _issue(body="#5 #6 #7")
        untrusted = _issue(number=6, body=SECRET)
        manager.find_issue.side_effect = _linked_reader(
            {
                5: RuntimeError("gone"),
                6: untrusted,
                7: _issue(number=7, title="T7", body="B7"),
            }
        )

        def body_trust(_manager: Any, data: IssueData) -> BodyTrustResult:
            if data is untrusted:
                return BodyTrustResult(status=BodyTrust.UNTRUSTED, reason="")
            return BodyTrustResult(status=BodyTrust.TRUSTED, reason="")

        trust.side_effect = body_trust

        linked = steps.read_linked_issues(run, issue)

        assert linked.texts == ["#7 T7\nB7"]
        assert linked.unreadable == [5, 6]
        assert all(SECRET not in text for text in linked.texts)

    def test_pull_request_reference_skipped_and_reported(
        self, run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        issue = _issue(body="#5 #6")
        manager.find_issue.side_effect = _linked_reader(
            {
                5: _issue(
                    number=5,
                    title="PR",
                    body=SECRET,
                    url=f"https://github.com/{FULL_NAME}/pull/5",
                ),
                6: _issue(number=6, title="T6", body="B6"),
            }
        )

        linked = steps.read_linked_issues(run, issue)

        assert linked.texts == ["#6 T6\nB6"]
        assert linked.unreadable == [5]
        assert all(SECRET not in text for text in linked.texts)

    def test_untrusted_author_title_withheld(
        self, run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        issue = _issue(body="#5")
        manager.find_issue.return_value = _issue(
            number=5,
            title=SECRET,
            body="B5",
            user="stranger",
            author_association="NONE",
        )

        linked = steps.read_linked_issues(run, issue)

        assert linked.texts == ["#5 (title withheld)\nB5"]

    def test_blocker_list_error(
        self, run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        issue = _issue(body="#5")
        manager.list_dependencies.side_effect = RuntimeError("boom")
        manager.find_issue.return_value = _issue(number=5, title="T", body="B")

        linked = steps.read_linked_issues(run, issue)

        assert linked.blockers_unreadable is True
        assert linked.texts == ["#5 T\nB"]

    def test_missing_issue_unreadable_without_warning(
        self,
        run: RunContext,
        manager: MagicMock,
        trust: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        issue = _issue(body="#5")
        manager.find_issue.return_value = None
        caplog.set_level(logging.DEBUG)

        linked = steps.read_linked_issues(run, issue)

        assert linked.texts == []
        assert linked.unreadable == [5]
        assert [r for r in caplog.records if r.levelno >= logging.WARNING] == []

    @pytest.mark.parametrize(
        "outcome",
        [
            BodyTrustResult(status=BodyTrust.LOOKUP_FAILED, reason=""),
            RuntimeError("boom"),
        ],
        ids=["lookup_failed", "raises"],
    )
    def test_failed_trust_check_unreadable(
        self,
        run: RunContext,
        manager: MagicMock,
        trust: MagicMock,
        outcome: BodyTrustResult | Exception,
    ) -> None:
        issue = _issue(body="#5")
        manager.find_issue.return_value = _issue(number=5, title="T", body=SECRET)
        # A one-item list makes the mock return the result or raise the exception.
        trust.side_effect = [outcome]

        linked = steps.read_linked_issues(run, issue)

        assert linked.texts == []
        assert linked.unreadable == [5]

    def test_comments_of_linked_issues_never_read(
        self, run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        issue = _issue(body="#5")
        manager.find_issue.return_value = _issue(number=5, title="T", body="B")

        steps.read_linked_issues(run, issue)

        assert {c[0] for c in manager.method_calls} == {
            "list_dependencies",
            "find_issue",
        }
