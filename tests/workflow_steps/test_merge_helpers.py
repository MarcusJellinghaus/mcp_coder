"""Tests for the neutral merge helpers shared by auto-merge and merge-pr."""

import logging
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from requests.exceptions import RetryError

from mcp_coder.mcp_workspace_github import GithubException
from mcp_coder.workflow_steps.merge import check_ci_on_sha, pr_head_sha, squash_merge
from mcp_coder.workflow_steps.merge_alerts import AlertGateResult, run_alert_gate

_MODULE = "mcp_coder.workflow_steps.merge"
_ALERTS = "mcp_coder.workflow_steps.merge_alerts"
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


def _feedback(
    alerts: list[dict[str, Any]] | None = None,
    unavailable: dict[str, Exception] | None = None,
) -> dict[str, Any]:
    return {
        "unresolved_threads": [],
        "resolved_thread_count": 0,
        "changes_requested": [],
        "conversation_comments": [],
        "alerts": alerts or [],
        "unavailable": unavailable or {},
        "skipped": {},
    }


def _github_error(status: int) -> GithubException:
    return GithubException(status, {"message": "nope"}, None)


ALERT = {"number": 51, "rule_id": "py/sql-injection"}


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


@dataclass
class GateMocks:
    """Patched collaborators of the alert gate."""

    pr_manager: MagicMock
    ci_manager: MagicMock


@pytest.fixture(name="gate")
def _gate() -> Iterator[GateMocks]:
    pr_manager = MagicMock()
    pr_manager.get_pr_feedback.return_value = _feedback()
    with (
        patch(f"{_ALERTS}.PullRequestManager", return_value=pr_manager),
        patch(f"{_ALERTS}.CIResultsManager") as ci_cls,
        patch(f"{_ALERTS}.time.sleep"),
    ):
        ci_cls.return_value.get_latest_ci_status.return_value = _run()
        yield GateMocks(pr_manager=pr_manager, ci_manager=ci_cls.return_value)


class TestRunAlertGate:
    """Verdicts of the alert gate."""

    def test_clear(self, gate: GateMocks) -> None:
        result = run_alert_gate(_PROJECT, 7, _SHA)

        assert result.verdict == "clear"
        assert result.detail is None
        assert result.feedback is gate.pr_manager.get_pr_feedback.return_value

    def test_open_alert(self, gate: GateMocks) -> None:
        feedback = _feedback(alerts=[ALERT])
        gate.pr_manager.get_pr_feedback.return_value = feedback

        result = run_alert_gate(_PROJECT, 7, _SHA)

        assert result == AlertGateResult("alerts", None, feedback)  # type: ignore[arg-type]

    def test_unavailable_error_is_check_failed(self, gate: GateMocks) -> None:
        feedback = _feedback(unavailable={"alerts": _github_error(500)})
        gate.pr_manager.get_pr_feedback.return_value = feedback

        result = run_alert_gate(_PROJECT, 7, _SHA)

        assert result.verdict == "check_failed"
        assert result.detail
        assert result.feedback is feedback

    @pytest.mark.parametrize(
        "exc",
        [
            pytest.param(_github_error(429), id="raw_429"),
            pytest.param(RetryError("retries exhausted"), id="retry_error"),
        ],
    )
    def test_unavailable_rate_limit(
        self, gate: GateMocks, caplog: pytest.LogCaptureFixture, exc: Exception
    ) -> None:
        feedback = _feedback(unavailable={"alerts": exc})
        gate.pr_manager.get_pr_feedback.return_value = feedback

        with caplog.at_level(logging.DEBUG):
            result = run_alert_gate(_PROJECT, 7, _SHA)

        assert result.verdict == "rate_limited"
        assert result.feedback is feedback
        assert any("GitHub rate limit hit" in message for message in caplog.messages)

    def test_code_scanning_failure_is_check_failed(self, gate: GateMocks) -> None:
        gate.ci_manager.get_latest_ci_status.return_value = _run(conclusion="failure")

        result = run_alert_gate(_PROJECT, 7, _SHA)

        assert result.verdict == "check_failed"
        assert result.detail is not None and "failure" in result.detail
        assert result.feedback is None
        gate.pr_manager.get_pr_feedback.assert_not_called()

    def test_auth_error_propagates(self, gate: GateMocks) -> None:
        gate.pr_manager.get_pr_feedback.side_effect = _github_error(401)

        with pytest.raises(GithubException):
            run_alert_gate(_PROJECT, 7, _SHA)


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
