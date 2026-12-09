"""Tests for the neutral merge helpers shared by auto-merge and merge-pr."""

from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from mcp_coder.workflow_steps.merge import check_ci_on_sha, pr_head_sha, squash_merge

_MODULE = "mcp_coder.workflow_steps.merge"
_PROJECT = Path("/fake/project")
_BRANCH = "123-feature"
_SHA = "a" * 40
_OTHER_SHA = "b" * 40


def _pr(head_sha: str = _SHA) -> dict[str, Any]:
    return {"number": 7, "title": "Add feature", "head_sha": head_sha}


def _run(
    sha: str = _SHA, status: str = "completed", conclusion: str | None = "success"
) -> dict[str, Any]:
    return {
        "run": {"commit_sha": sha, "status": status, "conclusion": conclusion},
        "jobs": [],
    }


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

            result = squash_merge(_PROJECT, _pr(), _SHA)  # type: ignore[arg-type]

        assert result is merge_result
        pr_cls.return_value.merge_pull_request.assert_called_once_with(
            7, "squash", sha=_SHA, commit_title="Add feature (#7)"
        )
