"""Tests for MergeOutcome.reason and rate_limit_reset at every outcome site."""

import logging
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.mcp_workspace_github import GithubException, GitHubRateLimitError
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.merge import MergeOutcome, run_auto_merge
from mcp_coder.workflow_steps.merge_alerts import AlertGateResult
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
THREAD = {"path": "a.py", "line": 1, "author": "rev", "body": "fix"}
CHANGES = {"author": "rev", "body": "no", "submitted_at": None}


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
        patch(
            f"{_CHECK}.run_alert_gate",
            return_value=AlertGateResult("clear", feedback=_feedback()),  # type: ignore[arg-type]
        ),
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
                "pr_created",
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


class TestAlertGateReasons:
    """Each alert-gate verdict maps to the bot's label, reason and reset time."""

    @pytest.fixture(name="gate")
    def _gate(self, pr_manager: MagicMock) -> Iterator[MagicMock]:
        with patch(f"{_CHECK}.run_alert_gate") as gate:
            yield gate

    def test_open_alerts(self, pr_manager: MagicMock, gate: MagicMock) -> None:
        gate.return_value = AlertGateResult(
            "alerts",
            feedback=_feedback(alerts=[{"number": 1}]),  # type: ignore[arg-type]
        )

        outcome = run_auto_merge(_PROJECT, _BRANCH, verified_sha=_SHA)

        assert outcome.label_id == "pr_created"
        assert outcome.reason == "alerts_open"
        assert outcome.rate_limit_reset is None
        pr_manager.merge_pull_request.assert_not_called()

    def test_rate_limited_alerts(self, pr_manager: MagicMock, gate: MagicMock) -> None:
        gate.return_value = AlertGateResult("rate_limited", rate_limit_reset=_RESET)

        outcome = run_auto_merge(_PROJECT, _BRANCH, verified_sha=_SHA)

        assert outcome.label_id == "pr_created"
        assert outcome.reason == "rate_limited"
        assert outcome.rate_limit_reset == _RESET
        pr_manager.merge_pull_request.assert_not_called()

    def test_alert_check_failed(self, pr_manager: MagicMock, gate: MagicMock) -> None:
        gate.return_value = AlertGateResult("check_failed", "code-scanning failed")

        outcome = run_auto_merge(_PROJECT, _BRANCH, verified_sha=_SHA)

        assert outcome.label_id == "merge_failed"
        assert outcome.reason == "alert_check_failed"
        assert outcome.rate_limit_reset is None
        pr_manager.merge_pull_request.assert_not_called()

    def test_unavailable_non_rate_limit_is_alert_check_failed(
        self, pr_manager: MagicMock, gate: MagicMock
    ) -> None:
        gate.return_value = AlertGateResult(
            "check_failed",
            "alerts unavailable: 500",
            _feedback(unavailable={"alerts": _github_error(500)}),  # type: ignore[arg-type]
        )

        outcome = run_auto_merge(_PROJECT, _BRANCH, verified_sha=_SHA)

        assert outcome.label_id == "merge_failed"
        assert outcome.reason == "alert_check_failed"
        assert dict(outcome.comment_fields)["Error"] == "alerts unavailable: 500"


class TestReviewReasons:
    """The review rule inside the check maps to the bot's label and reason."""

    @pytest.fixture(name="gate")
    def _gate(self, pr_manager: MagicMock) -> Iterator[MagicMock]:
        with patch(f"{_CHECK}.run_alert_gate") as gate:
            yield gate

    @pytest.mark.parametrize(
        ("feedback", "reason", "line"),
        [
            pytest.param(
                {**_feedback(), "unresolved_threads": [THREAD]},
                "threads",
                "Auto-merge: PR #7 has unresolved review threads — not merging",
                id="threads",
            ),
            pytest.param(
                {**_feedback(), "changes_requested": [CHANGES]},
                "changes_requested",
                "Auto-merge: PR #7 has a changes-requested review — not merging",
                id="changes_requested",
            ),
        ],
    )
    def test_open_review_is_pr_created(
        self,
        pr_manager: MagicMock,
        gate: MagicMock,
        caplog: pytest.LogCaptureFixture,
        feedback: dict[str, Any],
        reason: str,
        line: str,
    ) -> None:
        gate.return_value = AlertGateResult("clear", feedback=feedback)  # type: ignore[arg-type]

        with caplog.at_level(logging.DEBUG):
            outcome = run_auto_merge(_PROJECT, _BRANCH, verified_sha=_SHA)

        assert outcome == MergeOutcome("pr_created")
        assert outcome.reason == reason
        assert not outcome.exit_failure
        pr_manager.merge_pull_request.assert_not_called()
        output = [
            (r.name, r.getMessage()) for r in caplog.records if r.levelno == OUTPUT
        ]
        assert output.count((_MODULE, line)) == 1
        assert [msg for _, msg in output].count(line) == 1

    def test_unreadable_threads_is_review_read_failed(
        self, pr_manager: MagicMock, gate: MagicMock
    ) -> None:
        gate.return_value = AlertGateResult(
            "clear",
            feedback=_feedback(unavailable={"threads": _github_error(500)}),  # type: ignore[arg-type]
        )

        outcome = run_auto_merge(_PROJECT, _BRANCH, verified_sha=_SHA)

        assert outcome.label_id == "pr_created"
        assert outcome.reason == "review_read_failed"
        assert outcome.failed is True
        assert outcome.exit_failure
        fields = dict(outcome.comment_fields)
        assert list(fields) == ["Stage", "Error"]
        assert fields["Stage"] == "Auto-merge review check"
        assert fields["Error"] is not None and "500" in fields["Error"]
        pr_manager.merge_pull_request.assert_not_called()

    @pytest.mark.parametrize("section", ["threads", "comments"])
    def test_rate_limit_in_review_read(
        self, pr_manager: MagicMock, gate: MagicMock, section: str
    ) -> None:
        gate.return_value = AlertGateResult(
            "clear",
            feedback=_feedback(  # type: ignore[arg-type]
                unavailable={section: GitHubRateLimitError("x", reset_at=_RESET)}
            ),
        )

        outcome = run_auto_merge(_PROJECT, _BRANCH, verified_sha=_SHA)

        assert outcome.label_id == "pr_created"
        assert outcome.reason == "rate_limited"
        assert outcome.rate_limit_reset == _RESET
        pr_manager.merge_pull_request.assert_not_called()


def test_reason_and_reset_are_excluded_from_equality() -> None:
    assert MergeOutcome("pr_created", reason="pr_changed") == MergeOutcome("pr_created")
    assert MergeOutcome(
        "pr_created", reason="rate_limited", rate_limit_reset=_RESET
    ) == MergeOutcome("pr_created")
    assert MergeOutcome("pr_created", failed=True) == MergeOutcome("pr_created")


@pytest.mark.parametrize(
    ("outcome", "expected"),
    [
        pytest.param(MergeOutcome("merge_failed"), True, id="merge_failed"),
        pytest.param(MergeOutcome("pr_merge_conflict"), True, id="pr_merge_conflict"),
        pytest.param(MergeOutcome("pr_created"), False, id="pr_created"),
        pytest.param(MergeOutcome("merged"), False, id="merged"),
        pytest.param(
            MergeOutcome("pr_created", failed=True), True, id="pr_created_failed"
        ),
        pytest.param(
            MergeOutcome("merge_failed", failed=False), False, id="flag_overrides"
        ),
    ],
)
def test_exit_failure(outcome: MergeOutcome, expected: bool) -> None:
    assert outcome.exit_failure is expected
