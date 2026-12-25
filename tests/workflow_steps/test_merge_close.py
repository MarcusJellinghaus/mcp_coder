"""Tests for the issue close after a squash-merge into a non-default branch."""

import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.mcp_workspace_github import GithubException, GitHubRateLimitError
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.merge_check import squash_merge

_MODULE = "mcp_coder.workflow_steps.merge_check"
_PROJECT = Path("/fake/project")
_SHA = "a" * 40
_BASE = "epic-branch"
_DEFAULT = "main"
_PHRASE = "close it by hand"


def _pr(base: str = _BASE, body: str | None = "Closes #12") -> dict[str, Any]:
    pr: dict[str, Any] = {"number": 7, "title": "Add feature", "base_branch": base}
    if body is not None:
        pr["body"] = body
    return pr


def _merge(outcome: str = "merged", status: int | None = 200) -> dict[str, Any]:
    return {
        "merged": outcome == "merged",
        "outcome": outcome,
        "sha": None,
        "message": "msg",
        "status": status,
    }


def _issue(number: int, state: str = "open", kind: str = "issues") -> dict[str, Any]:
    return {
        "number": number,
        "state": state,
        "url": f"https://github.com/o/r/{kind}/{number}",
    }


class _Mocks:
    """Patched managers of squash_merge."""

    def __init__(self, pr_cls: MagicMock, issue_cls: MagicMock) -> None:
        self.pr_cls = pr_cls
        self.issue_cls = issue_cls
        self.issues = issue_cls.return_value


@pytest.fixture(name="mocks")
def _mocks_fixture() -> Iterator[_Mocks]:
    with (
        patch(f"{_MODULE}.PullRequestManager") as pr_cls,
        patch(f"{_MODULE}.IssueManager") as issue_cls,
    ):
        pr_cls.return_value.merge_pull_request.return_value = _merge()
        manager = issue_cls.return_value
        manager.get_default_branch.return_value = _DEFAULT
        manager.get_issue_or_raise.side_effect = _issue
        manager.close_issue.side_effect = lambda n: _issue(n, "closed")
        manager.add_comment.return_value = {"id": 99}
        yield _Mocks(pr_cls, issue_cls)


def _merge_pr(pr: dict[str, Any]) -> str:
    return squash_merge(_PROJECT, pr, _SHA).kind  # type: ignore[arg-type]


def _warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]


class TestCloseAfterMerge:
    """squash_merge closes the PR's issues after a merge into a non-default branch."""

    def test_default_base_closes_nothing(self, mocks: _Mocks) -> None:
        assert _merge_pr(_pr(base=_DEFAULT)) == "merged"

        mocks.issues.close_issue.assert_not_called()
        mocks.issues.add_comment.assert_not_called()

    def test_non_default_base_closes_and_comments(
        self, mocks: _Mocks, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.DEBUG, logger=_MODULE)

        assert _merge_pr(_pr()) == "merged"

        mocks.issues.close_issue.assert_called_once_with(12)
        mocks.issues.add_comment.assert_called_once()
        number, body = mocks.issues.add_comment.call_args.args
        assert number == 12
        assert "PR #7" in body
        assert f"`{_BASE}`" in body
        assert f"`{_DEFAULT}`" in body
        outputs = [r.getMessage() for r in caplog.records if r.levelno == OUTPUT]
        assert f"Closed issue #12: PR #7 merged into {_BASE}" in outputs

    @pytest.mark.parametrize(
        "body",
        [
            pytest.param("No keyword here", id="no_keyword"),
            pytest.param(None, id="no_body"),
        ],
    )
    def test_no_closing_keyword_makes_no_call(
        self, mocks: _Mocks, caplog: pytest.LogCaptureFixture, body: str | None
    ) -> None:
        caplog.set_level(logging.INFO, logger=_MODULE)

        assert _merge_pr(_pr(body=body)) == "merged"

        mocks.issue_cls.assert_not_called()
        assert any(
            "nothing to close" in r.getMessage()
            for r in caplog.records
            if r.levelno == logging.INFO
        )

    def test_already_closed_issue_is_skipped(self, mocks: _Mocks) -> None:
        mocks.issues.get_issue_or_raise.side_effect = lambda n: _issue(n, "closed")

        _merge_pr(_pr())

        mocks.issues.close_issue.assert_not_called()
        mocks.issues.add_comment.assert_not_called()

    @pytest.mark.parametrize(
        "close_effect",
        [
            pytest.param({"side_effect": lambda n: _issue(0, "")}, id="empty_issue"),
            pytest.param(
                {"side_effect": GithubException(403, {"message": "nope"}, None)},
                id="403",
            ),
            pytest.param(
                {"side_effect": GitHubRateLimitError("limit")}, id="rate_limit"
            ),
        ],
    )
    def test_failed_close_warns(
        self,
        mocks: _Mocks,
        caplog: pytest.LogCaptureFixture,
        close_effect: dict[str, Any],
    ) -> None:
        mocks.issues.close_issue.configure_mock(**close_effect)

        assert _merge_pr(_pr()) == "merged"

        warnings = _warnings(caplog)
        assert any(_PHRASE in w and "#12" in w for w in warnings)
        mocks.issues.add_comment.assert_not_called()

    def test_already_merged_405_closes_issue(self, mocks: _Mocks) -> None:
        mocks.pr_cls.return_value.merge_pull_request.return_value = _merge(
            "merged", 405
        )

        assert _merge_pr(_pr()) == "merged"

        mocks.issues.close_issue.assert_called_once_with(12)

    def test_default_branch_lookup_failure_warns_per_issue(
        self, mocks: _Mocks, caplog: pytest.LogCaptureFixture
    ) -> None:
        mocks.issues.get_default_branch.side_effect = ValueError("no repo")

        assert _merge_pr(_pr(body="Closes #12\nFixes #13")) == "merged"

        warnings = [w for w in _warnings(caplog) if _PHRASE in w]
        assert len(warnings) == 2
        assert "#12" in warnings[0]
        assert "#13" in warnings[1]
        mocks.issues.close_issue.assert_not_called()

    def test_pull_request_number_is_skipped(self, mocks: _Mocks) -> None:
        mocks.issues.get_issue_or_raise.side_effect = lambda n: _issue(n, kind="pull")

        _merge_pr(_pr())

        mocks.issues.close_issue.assert_not_called()

    def test_first_close_failure_does_not_stop_second(
        self, mocks: _Mocks, caplog: pytest.LogCaptureFixture
    ) -> None:
        def close(n: int) -> dict[str, Any]:
            if n == 12:
                raise GithubException(500, {"message": "boom"}, None)
            return _issue(n, "closed")

        mocks.issues.close_issue.side_effect = close

        assert _merge_pr(_pr(body="Closes #12, closes #13")) == "merged"

        assert [c.args[0] for c in mocks.issues.close_issue.call_args_list] == [12, 13]
        mocks.issues.add_comment.assert_called_once()
        assert mocks.issues.add_comment.call_args.args[0] == 13
        assert any(_PHRASE in w and "#12" in w for w in _warnings(caplog))

    def test_not_merged_makes_no_issue_call(self, mocks: _Mocks) -> None:
        mocks.pr_cls.return_value.merge_pull_request.return_value = _merge(
            "refused", 405
        )

        assert _merge_pr(_pr()) == "refused"

        mocks.issue_cls.assert_not_called()

    @pytest.mark.parametrize(
        "setup",
        [
            pytest.param("ok", id="closed"),
            pytest.param("fail", id="close_failed"),
            pytest.param("lookup", id="lookup_failed"),
        ],
    )
    def test_no_log_line_mimics_merge_pr_output(
        self, mocks: _Mocks, caplog: pytest.LogCaptureFixture, setup: str
    ) -> None:
        if setup == "fail":
            mocks.issues.close_issue.side_effect = RuntimeError("x")
        if setup == "lookup":
            mocks.issues.get_default_branch.side_effect = RuntimeError("x")
        caplog.set_level(logging.DEBUG, logger=_MODULE)

        _merge_pr(_pr())

        for record in caplog.records:
            message = record.getMessage()
            assert not message.startswith("merged PR #")
            assert not message.startswith("refused: ")

    @pytest.mark.parametrize(
        "comment_effect",
        [
            pytest.param({"return_value": {"id": 0}}, id="empty_comment"),
            pytest.param(
                {"side_effect": GithubException(403, {"message": "nope"}, None)},
                id="raises",
            ),
        ],
    )
    def test_failed_comment_warns_without_phrase(
        self,
        mocks: _Mocks,
        caplog: pytest.LogCaptureFixture,
        comment_effect: dict[str, Any],
    ) -> None:
        mocks.issues.add_comment.configure_mock(**comment_effect)
        caplog.set_level(logging.DEBUG, logger=_MODULE)

        assert _merge_pr(_pr()) == "merged"

        mocks.issues.close_issue.assert_called_once_with(12)
        outputs = [r.getMessage() for r in caplog.records if r.levelno == OUTPUT]
        assert f"Closed issue #12: PR #7 merged into {_BASE}" in outputs
        warnings = _warnings(caplog)
        assert any("#12" in w for w in warnings)
        assert not any(_PHRASE in w for w in warnings)
