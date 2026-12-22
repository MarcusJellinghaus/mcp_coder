"""Tests for the merge check and merge attempt shared by all merge callers."""

import logging
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from requests.exceptions import RetryError

from mcp_coder.mcp_workspace_github import GithubException, GitHubRateLimitError
from mcp_coder.workflow_steps.merge_check import (
    check_ci_on_sha,
    find_single_pr,
    is_real_green,
    pr_head_sha,
    review_block,
    squash_merge,
)

_MODULE = "mcp_coder.workflow_steps.merge_check"
_PROJECT = Path("/fake/project")
_URL = "https://github.com/o/r"
_BRANCH = "123-feature"
_SHA = "a" * 40
_OTHER_SHA = "b" * 40


def _pr(head_sha: str | None = _SHA) -> dict[str, Any]:
    return {"number": 7, "title": "Add feature", "head_sha": head_sha}


def _run(
    sha: str = _SHA, status: str = "completed", conclusion: str | None = "success"
) -> dict[str, Any]:
    return {
        "run": {"commit_sha": sha, "status": status, "conclusion": conclusion},
        "jobs": [],
    }


def _green(sha: str | None = _SHA) -> dict[str, Any]:
    return {"run": {"commit_sha": sha, "conclusion": "success"}, "jobs": []}


def _merge(outcome: str, status: int | None, message: str = "msg") -> dict[str, Any]:
    return {
        "merged": outcome == "merged",
        "outcome": outcome,
        "sha": None,
        "message": message,
        "status": status,
    }


def _feedback(
    threads: list[dict[str, Any]] | None = None,
    changes_requested: list[dict[str, Any]] | None = None,
    unavailable: dict[str, Exception] | None = None,
) -> dict[str, Any]:
    return {
        "unresolved_threads": threads or [],
        "resolved_thread_count": 0,
        "commented_reviews": [],
        "changes_requested": changes_requested or [],
        "conversation_comments": [],
        "alerts": [],
        "unavailable": unavailable or {},
        "skipped": {},
    }


THREAD = {"path": "a.py", "line": 1, "author": "rev", "body": "fix"}
CHANGES = {"author": "rev", "body": "no", "submitted_at": None}


class TestIsRealGreen:
    """is_real_green requires a green run for exactly the expected commit."""

    @pytest.mark.parametrize(
        ("ci_status", "ci_ok", "expected_sha", "expected"),
        [
            pytest.param(_green(), True, _SHA, True, id="green_on_sha"),
            pytest.param(None, True, _SHA, False, id="soft_pass"),
            pytest.param(_green(), False, _SHA, False, id="red"),
            pytest.param(_green(_OTHER_SHA), True, _SHA, False, id="other_sha"),
            pytest.param(_green(None), True, _SHA, False, id="run_without_sha"),
            pytest.param({}, True, _SHA, False, id="no_run"),
            pytest.param(_green(), True, None, False, id="no_expected_sha"),
        ],
    )
    def test_is_real_green(
        self,
        ci_status: dict[str, Any] | None,
        ci_ok: bool,
        expected_sha: str | None,
        expected: bool,
    ) -> None:
        assert is_real_green(ci_status, ci_ok, expected_sha) is expected  # type: ignore[arg-type]


class TestCheckCiOnSha:
    """CI verdict for one commit."""

    @pytest.mark.parametrize(
        ("poll_result", "sha", "expected"),
        [
            pytest.param((_run(), True), _SHA, "green", id="green_on_sha"),
            pytest.param(
                (_run(conclusion="failure"), False), _SHA, "failed", id="failed"
            ),
            pytest.param((None, True), _SHA, "soft", id="no_ci"),
            pytest.param((_run(_OTHER_SHA), True), _SHA, "soft", id="green_other_sha"),
            pytest.param((_run(), True), None, "soft", id="sha_none"),
        ],
    )
    def test_verdict(
        self, poll_result: tuple[Any, bool], sha: str | None, expected: str
    ) -> None:
        with (
            patch(f"{_MODULE}.CIResultsManager") as ci_cls,
            patch(
                f"{_MODULE}._poll_for_ci_completion", return_value=poll_result
            ) as poll_ci,
        ):
            assert check_ci_on_sha(_PROJECT, _BRANCH, sha) == expected

        poll_ci.assert_called_once_with(ci_cls.return_value, _BRANCH, expected_sha=sha)


class TestFindSinglePr:
    """The branch's single open PR with a head SHA."""

    @pytest.mark.parametrize(
        "prs",
        [
            pytest.param([], id="no_pr"),
            pytest.param([_pr(), _pr(_OTHER_SHA)], id="two_prs"),
            pytest.param([_pr(None)], id="no_head_sha"),
        ],
    )
    def test_not_single_is_none_with_warning(
        self, prs: list[dict[str, Any]], caplog: pytest.LogCaptureFixture
    ) -> None:
        with (
            patch(f"{_MODULE}.PullRequestManager") as pr_cls,
            caplog.at_level(logging.WARNING, logger=_MODULE),
        ):
            pr_cls.return_value.find_pull_request_by_head.return_value = prs

            assert find_single_pr(_PROJECT, _BRANCH) is None

        assert (
            _MODULE,
            logging.WARNING,
            "Auto-merge skipped: expected one open PR with a head SHA for "
            f"{_BRANCH}, found {len(prs)}",
        ) in caplog.record_tuples

    def test_one_pr_is_returned(self) -> None:
        pr = _pr()
        with patch(f"{_MODULE}.PullRequestManager") as pr_cls:
            pr_cls.return_value.find_pull_request_by_head.return_value = [pr]

            assert find_single_pr(_PROJECT, _BRANCH) is pr

        pr_cls.return_value.find_pull_request_by_head.assert_called_once_with(_BRANCH)

    @pytest.mark.parametrize(
        ("target", "expected_kwargs"),
        [
            pytest.param(_PROJECT, {"project_dir": _PROJECT}, id="path"),
            pytest.param(_URL, {"repo_url": _URL}, id="url"),
        ],
    )
    def test_manager_built_for_target(
        self, target: Path | str, expected_kwargs: dict[str, Any]
    ) -> None:
        with patch(f"{_MODULE}.PullRequestManager") as pr_cls:
            pr_cls.return_value.find_pull_request_by_head.return_value = [_pr()]

            find_single_pr(target, _BRANCH)

        pr_cls.assert_called_once_with(**expected_kwargs)


class TestPrHeadSha:
    """Head SHA of the branch's single open PR."""

    @pytest.mark.parametrize(
        ("prs", "expected"),
        [
            pytest.param([_pr()], _SHA, id="one_pr"),
            pytest.param([], None, id="no_pr"),
            pytest.param([_pr(), _pr(_OTHER_SHA)], None, id="two_prs"),
        ],
    )
    def test_head_sha(self, prs: list[dict[str, Any]], expected: str | None) -> None:
        with patch(f"{_MODULE}.PullRequestManager") as pr_cls:
            pr_cls.return_value.find_pull_request_by_head.return_value = prs

            assert pr_head_sha(_PROJECT, _BRANCH) == expected

        pr_cls.return_value.find_pull_request_by_head.assert_called_once_with(_BRANCH)


class TestReviewBlock:
    """Review judgement of one get_pr_feedback read."""

    @pytest.mark.parametrize(
        ("feedback", "expected"),
        [
            pytest.param(_feedback(), None, id="clean"),
            pytest.param(_feedback(threads=[THREAD]), "threads", id="threads"),
            pytest.param(
                _feedback(changes_requested=[CHANGES]),
                "changes_requested",
                id="changes_requested",
            ),
            pytest.param(
                _feedback(
                    unavailable={
                        "threads": GithubException(500, {"message": "x"}, None)
                    }
                ),
                "review_read_failed",
                id="threads_unreadable",
            ),
            pytest.param(
                _feedback(
                    unavailable={
                        "comments": GithubException(500, {"message": "x"}, None)
                    }
                ),
                None,
                id="comments_unreadable",
            ),
        ],
    )
    def test_block(self, feedback: dict[str, Any], expected: str | None) -> None:
        assert review_block(feedback) == expected  # type: ignore[arg-type]

    @pytest.mark.parametrize("section", ["threads", "comments"])
    def test_rate_limit_raises(self, section: str) -> None:
        feedback = _feedback(unavailable={section: RetryError("retries exhausted")})

        with pytest.raises(GitHubRateLimitError):
            review_block(feedback)  # type: ignore[arg-type]


class TestSquashMerge:
    """The squash-merge call with the SHA guard."""

    @pytest.mark.parametrize(
        "merge_result",
        [
            pytest.param(
                {
                    "merged": True,
                    "outcome": "merged",
                    "sha": None,
                    "message": "merged",
                    "status": 200,
                },
                id="merged",
            ),
            pytest.param(
                {
                    "merged": False,
                    "outcome": "refused",
                    "sha": None,
                    "message": "not mergeable",
                    "status": 405,
                },
                id="refused",
            ),
        ],
    )
    def test_calls_merge_and_returns_result(self, merge_result: dict[str, Any]) -> None:
        with patch(f"{_MODULE}.PullRequestManager") as pr_cls:
            pr_cls.return_value.merge_pull_request.return_value = merge_result

            attempt = squash_merge(_PROJECT, _pr(), _SHA)  # type: ignore[arg-type]

        assert attempt.result is merge_result
        pr_cls.return_value.merge_pull_request.assert_called_once_with(
            7, "squash", sha=_SHA, commit_title="Add feature (#7)"
        )

    @pytest.mark.parametrize(
        ("merge_result", "expected_kind"),
        [
            pytest.param(_merge("merged", 200), "merged", id="merged_200"),
            pytest.param(_merge("refused", 409), "pr_changed", id="refused_409"),
            pytest.param(_merge("error", 429), "rate_limited", id="error_429"),
            pytest.param(_merge("refused", 405), "refused", id="refused_405"),
            pytest.param(_merge("error", 500), "error", id="error_500"),
        ],
    )
    def test_kind(self, merge_result: dict[str, Any], expected_kind: str) -> None:
        with patch(f"{_MODULE}.PullRequestManager") as pr_cls:
            pr_cls.return_value.merge_pull_request.return_value = merge_result

            attempt = squash_merge(_PROJECT, _pr(), _SHA)  # type: ignore[arg-type]

        assert attempt.kind == expected_kind
