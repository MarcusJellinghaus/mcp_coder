"""Tests for MergeOutcome.reason and rate_limit_reset at every outcome site."""

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.mcp_workspace_github import GithubException, GitHubRateLimitError
from mcp_coder.workflow_steps.merge import (
    MergeOutcome,
    _check_alert_gate,
    run_auto_merge,
)
from mcp_coder.workflow_steps.rebase import RebaseOutcome

_MODULE = "mcp_coder.workflow_steps.merge"
_CHECK = "mcp_coder.workflow_steps.merge_check"
_ALERTS = "mcp_coder.workflow_steps.merge_alerts"
_REBASE = "mcp_coder.workflow_steps.rebase.git_only"
_PROJECT = Path("/fake/project")
_BRANCH = "123-feature"
_SHA = "a" * 40
_NEW_SHA = "b" * 40
_RESET = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)


def _pr(head_sha: str | None = _SHA) -> dict[str, Any]:
    return {"number": 7, "title": "Add feature", "head_sha": head_sha}


def _merge(outcome: str, status: int | None, message: str = "msg") -> dict[str, Any]:
    return {
        "merged": outcome == "merged",
        "outcome": outcome,
        "sha": None,
        "message": message,
        "status": status,
    }


def _feedback(
    alerts: list[dict[str, Any]] | None = None,
    unavailable: dict[str, Exception] | None = None,
) -> dict[str, Any]:
    return {
        "unresolved_threads": [],
        "resolved_thread_count": 0,
        "commented_reviews": [],
        "changes_requested": [],
        "conversation_comments": [],
        "alerts": alerts or [],
        "unavailable": unavailable or {},
        "skipped": {},
    }


@pytest.fixture(name="pr_manager")
def _pr_manager() -> Iterator[MagicMock]:
    pr_manager = MagicMock()
    pr_manager.find_pull_request_by_head.return_value = [_pr()]
    pr_manager.merge_pull_request.return_value = _merge("merged", 200)
    pr_manager.get_pr_feedback.return_value = _feedback()
    with (
        patch(f"{_CHECK}.PullRequestManager", return_value=pr_manager),
        patch(f"{_CHECK}.CIResultsManager"),
        patch(f"{_MODULE}.get_latest_commit_sha", return_value=_SHA),
        patch(f"{_CHECK}._poll_for_ci_completion", return_value=(None, True)),
        patch(f"{_MODULE}.poll_mergeable_state", return_value="blocked"),
        patch(f"{_REBASE}.get_latest_commit_sha", return_value=_SHA),
        patch(
            f"{_REBASE}.attempt_rebase_and_push",
            return_value=RebaseOutcome("rebase_failed", "main"),
        ),
        patch(f"{_REBASE}._reset_hard", return_value=True),
        patch(f"{_MODULE}._check_alert_gate", return_value=None),
        patch(f"{_ALERTS}.time.sleep"),
    ):
        yield pr_manager


def _github_error(status: int) -> GithubException:
    return GithubException(status, {"message": "nope"}, None)


class TestRunAutoMergeReasons:
    """Each outcome site of run_auto_merge sets its reason and reset time."""

    @pytest.mark.parametrize(
        ("setup", "label", "reason", "reset"),
        [
            pytest.param(
                {"find_pull_request_by_head": {"return_value": []}},
                "pr_created",
                "pr_changed",
                None,
                id="no_pr",
            ),
            pytest.param(
                {"find_pull_request_by_head": {"return_value": [_pr(None)]}},
                "pr_created",
                "pr_changed",
                None,
                id="no_head_sha",
            ),
            pytest.param(
                {
                    "find_pull_request_by_head": {
                        "side_effect": [[_pr()], [_pr(_NEW_SHA)]]
                    }
                },
                "pr_created",
                "pr_changed",
                None,
                id="head_moved",
            ),
            pytest.param(
                {"merge_pull_request": {"return_value": _merge("error", 429)}},
                "pr_created",
                "rate_limited",
                None,
                id="merge_429",
            ),
            pytest.param(
                {"merge_pull_request": {"return_value": _merge("refused", 409)}},
                "merge_failed",
                "pr_changed",
                None,
                id="merge_409",
            ),
            pytest.param(
                {"merge_pull_request": {"return_value": _merge("refused", 405)}},
                "merge_failed",
                "merge_failed",
                None,
                id="merge_405_not_dirty",
            ),
            pytest.param(
                {"merge_pull_request": {"return_value": _merge("error", 500)}},
                "merge_failed",
                "merge_failed",
                None,
                id="merge_error",
            ),
            pytest.param(
                {
                    "merge_pull_request": {
                        "side_effect": GitHubRateLimitError("x", reset_at=_RESET)
                    }
                },
                "pr_created",
                "rate_limited",
                _RESET,
                id="rate_limit_exception",
            ),
            pytest.param(
                {"merge_pull_request": {"side_effect": _github_error(401)}},
                "merge_failed",
                "merge_failed",
                None,
                id="exception_401",
            ),
            pytest.param(
                {"merge_pull_request": {"side_effect": _github_error(403)}},
                "merge_failed",
                "merge_failed",
                None,
                id="exception_403",
            ),
        ],
    )
    def test_reason(
        self,
        pr_manager: MagicMock,
        setup: dict[str, dict[str, Any]],
        label: str,
        reason: str,
        reset: datetime | None,
    ) -> None:
        for method, kwargs in setup.items():
            getattr(pr_manager, method).configure_mock(**kwargs)

        outcome = run_auto_merge(_PROJECT, _BRANCH, verified_sha=_SHA)

        assert outcome.label_id == label
        assert outcome.reason == reason
        assert outcome.rate_limit_reset == reset

    def test_failed_rebase_is_merge_failed(self, pr_manager: MagicMock) -> None:
        pr_manager.merge_pull_request.return_value = _merge("refused", 405)

        with patch(f"{_MODULE}.poll_mergeable_state", return_value="dirty"):
            outcome = run_auto_merge(_PROJECT, _BRANCH, verified_sha=_SHA)

        assert outcome.label_id == "merge_failed"
        assert outcome.reason == "merge_failed"
        assert outcome.rate_limit_reset is None

    @pytest.mark.parametrize(
        "label", ["merged", "pr_merge_conflict", "failing_ci", "pr_created"]
    )
    def test_bot_only_outcomes_have_no_reason(
        self, pr_manager: MagicMock, label: str
    ) -> None:
        verified: str | None = _SHA
        ci_result: tuple[Any, bool] = (None, True)
        if label == "pr_merge_conflict":
            pr_manager.merge_pull_request.return_value = _merge("refused", 405)
        elif label == "failing_ci":
            verified = None
            ci_result = ({"run": {"commit_sha": _SHA}}, False)
        elif label == "pr_created":
            verified = None  # soft pass: no CI run found
        with (
            patch(f"{_MODULE}.poll_mergeable_state", return_value="dirty"),
            patch(
                f"{_REBASE}.attempt_rebase_and_push",
                return_value=RebaseOutcome("conflict", "main"),
            ),
            patch(f"{_CHECK}._poll_for_ci_completion", return_value=ci_result),
        ):
            outcome = run_auto_merge(_PROJECT, _BRANCH, verified_sha=verified)

        assert outcome.label_id == label
        assert outcome.reason is None
        assert outcome.rate_limit_reset is None

    def test_alert_gate_outcome_keeps_its_reason(self, pr_manager: MagicMock) -> None:
        blocked = MergeOutcome("pr_created", reason="alerts_open")

        with patch(f"{_MODULE}._check_alert_gate", return_value=blocked):
            outcome = run_auto_merge(_PROJECT, _BRANCH, verified_sha=_SHA)

        assert outcome.reason == "alerts_open"
        pr_manager.merge_pull_request.assert_not_called()


class TestCheckAlertGateReasons:
    """The alert gate (unpatched) sets its reason and reset time."""

    @pytest.fixture(name="feedback")
    def _feedback_mock(self) -> Iterator[MagicMock]:
        pr_manager = MagicMock()
        pr_manager.get_pr_feedback.return_value = _feedback()
        with (
            patch(f"{_ALERTS}.PullRequestManager", return_value=pr_manager),
            patch(f"{_ALERTS}._wait_for_code_scanning", return_value=None),
        ):
            yield pr_manager.get_pr_feedback

    def test_open_alerts(self, feedback: MagicMock) -> None:
        feedback.return_value = _feedback(alerts=[{"number": 1}])

        outcome = _check_alert_gate(_PROJECT, 7, _SHA)

        assert outcome is not None
        assert outcome.label_id == "pr_created"
        assert outcome.reason == "alerts_open"
        assert outcome.rate_limit_reset is None

    def test_rate_limited_alerts(self, feedback: MagicMock) -> None:
        feedback.return_value = _feedback(
            unavailable={"alerts": GitHubRateLimitError("x", reset_at=_RESET)}
        )

        outcome = _check_alert_gate(_PROJECT, 7, _SHA)

        assert outcome is not None
        assert outcome.label_id == "pr_created"
        assert outcome.reason == "rate_limited"
        assert outcome.rate_limit_reset == _RESET

    def test_alert_check_failed(self, feedback: MagicMock) -> None:
        with patch(
            f"{_ALERTS}._wait_for_code_scanning", return_value="code-scanning failed"
        ):
            outcome = _check_alert_gate(_PROJECT, 7, _SHA)

        assert outcome is not None
        assert outcome.label_id == "merge_failed"
        assert outcome.reason == "alert_check_failed"
        assert outcome.rate_limit_reset is None
        feedback.assert_not_called()

    def test_unavailable_non_rate_limit_is_alert_check_failed(
        self, feedback: MagicMock
    ) -> None:
        feedback.return_value = _feedback(unavailable={"alerts": _github_error(500)})

        outcome = _check_alert_gate(_PROJECT, 7, _SHA)

        assert outcome is not None
        assert outcome.reason == "alert_check_failed"


def test_reason_and_reset_are_excluded_from_equality() -> None:
    assert MergeOutcome("pr_created", reason="pr_changed") == MergeOutcome("pr_created")
    assert MergeOutcome(
        "pr_created", reason="rate_limited", rate_limit_reset=_RESET
    ) == MergeOutcome("pr_created")
