"""Tests for run_auto_merge and the alert gate with a repo URL as target."""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.mcp_workspace_github import GithubException, GitHubRateLimitError
from mcp_coder.workflow_steps.merge import (
    MergeOutcome,
    _check_alert_gate,
    run_auto_merge,
)

_MODULE = "mcp_coder.workflow_steps.merge"
_CHECK = "mcp_coder.workflow_steps.merge_check"
_ALERTS = "mcp_coder.workflow_steps.merge_alerts"
URL = "https://github.com/o/r"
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


def _feedback(alerts: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "unresolved_threads": [],
        "resolved_thread_count": 0,
        "commented_reviews": [],
        "changes_requested": [],
        "conversation_comments": [],
        "alerts": alerts or [],
        "unavailable": {},
        "skipped": {},
    }


@dataclass
class Mocks:
    """Patched collaborators of run_auto_merge."""

    pr_manager: MagicMock
    pr_manager_cls: MagicMock
    ci_manager_cls: MagicMock
    poll_state: MagicMock
    local_only: dict[str, MagicMock]

    def assert_no_local_calls(self) -> None:
        """Assert no function that needs a checkout was called."""
        for name, mock in self.local_only.items():
            assert not mock.called, f"{name} was called in repo-URL mode"


_LOCAL_ONLY = (
    "get_latest_commit_sha",
    "rebase_and_push_or_reset",
)
_CHECK_LOCAL_ONLY = ("_poll_for_ci_completion",)


@pytest.fixture(name="mocks")
def _mocks() -> Iterator[Mocks]:
    pr_manager = MagicMock()
    pr_manager.find_pull_request_by_head.return_value = [_pr()]
    pr_manager.merge_pull_request.return_value = _merge("merged", 200)
    pr_manager.get_pr_feedback.return_value = _feedback()
    local_only = {name: MagicMock(name=name) for name in _LOCAL_ONLY}
    check_local_only = {name: MagicMock(name=name) for name in _CHECK_LOCAL_ONLY}
    with (
        patch(
            f"{_CHECK}.PullRequestManager", return_value=pr_manager
        ) as pr_manager_cls,
        patch(f"{_ALERTS}.PullRequestManager", pr_manager_cls),
        patch(f"{_ALERTS}.CIResultsManager") as ci_manager_cls,
        patch(f"{_MODULE}.poll_mergeable_state", return_value="blocked") as poll,
        patch(f"{_ALERTS}._wait_for_code_scanning", return_value=None),
        patch(f"{_ALERTS}.time.sleep"),
        patch.multiple(_MODULE, **local_only),
        patch.multiple(_CHECK, **check_local_only),
    ):
        yield Mocks(
            pr_manager,
            pr_manager_cls,
            ci_manager_cls,
            poll,
            local_only | check_local_only,
        )


def _github_error(status: int) -> GithubException:
    return GithubException(status, {"message": "nope"}, None)


def _fields(outcome: MergeOutcome) -> dict[str, str | None]:
    return dict(outcome.comment_fields)


class TestRunAutoMergeRepoUrl:
    """run_auto_merge with a repo URL target never touches a checkout."""

    def test_managers_get_repo_url(self, mocks: Mocks) -> None:
        run_auto_merge(URL, _BRANCH, verified_sha=_SHA)

        assert mocks.pr_manager_cls.call_args_list
        for call in mocks.pr_manager_cls.call_args_list:
            assert call.args == ()
            assert call.kwargs == {"repo_url": URL}
        mocks.assert_no_local_calls()

    def test_missing_verified_sha_raises(self, mocks: Mocks) -> None:
        with pytest.raises(ValueError):
            run_auto_merge(URL, _BRANCH)

        mocks.pr_manager_cls.assert_not_called()
        mocks.assert_no_local_calls()

    def test_green_path_merges(self, mocks: Mocks) -> None:
        outcome = run_auto_merge(URL, _BRANCH, verified_sha=_SHA)

        assert outcome == MergeOutcome("merged")
        assert outcome.reason is None
        mocks.pr_manager.merge_pull_request.assert_called_once_with(
            7, "squash", sha=_SHA, commit_title="Add feature (#7)"
        )
        mocks.assert_no_local_calls()

    def test_head_moved_is_pr_changed(self, mocks: Mocks) -> None:
        mocks.pr_manager.find_pull_request_by_head.side_effect = [
            [_pr()],
            [_pr(_NEW_SHA)],
        ]

        outcome = run_auto_merge(URL, _BRANCH, verified_sha=_SHA)

        assert outcome.label_id == "pr_created"
        assert outcome.reason == "pr_changed"
        mocks.pr_manager.merge_pull_request.assert_not_called()
        mocks.assert_no_local_calls()

    def test_409_is_pr_changed_without_fields(self, mocks: Mocks) -> None:
        mocks.pr_manager.merge_pull_request.return_value = _merge("refused", 409)

        outcome = run_auto_merge(URL, _BRANCH, verified_sha=_SHA)

        assert outcome.label_id == "pr_created"
        assert outcome.reason == "pr_changed"
        assert outcome.comment_fields == ()
        mocks.poll_state.assert_not_called()
        mocks.assert_no_local_calls()

    def test_429_result_is_rate_limited(self, mocks: Mocks) -> None:
        mocks.pr_manager.merge_pull_request.return_value = _merge("error", 429)

        outcome = run_auto_merge(URL, _BRANCH, verified_sha=_SHA)

        assert outcome.label_id == "pr_created"
        assert outcome.reason == "rate_limited"
        assert outcome.rate_limit_reset is None
        mocks.assert_no_local_calls()

    def test_rate_limit_exception_carries_reset(self, mocks: Mocks) -> None:
        mocks.pr_manager.merge_pull_request.side_effect = GitHubRateLimitError(
            "x", reset_at=_RESET
        )

        outcome = run_auto_merge(URL, _BRANCH, verified_sha=_SHA)

        assert outcome.label_id == "pr_created"
        assert outcome.reason == "rate_limited"
        assert outcome.rate_limit_reset == _RESET
        mocks.assert_no_local_calls()

    @pytest.mark.parametrize("state", ["dirty", "behind"])
    def test_dirty_or_behind_is_pr_created_without_rebase(
        self, mocks: Mocks, state: str
    ) -> None:
        mocks.pr_manager.merge_pull_request.return_value = _merge("refused", 405)
        mocks.poll_state.return_value = state

        outcome = run_auto_merge(URL, _BRANCH, verified_sha=_SHA)

        assert outcome.label_id == "pr_created"
        assert outcome.reason == state
        assert outcome.comment_fields == ()
        mocks.poll_state.assert_called_once_with(URL, _BRANCH)
        mocks.pr_manager.merge_pull_request.assert_called_once()
        mocks.assert_no_local_calls()

    def test_405_clean_is_merge_failed_with_branch_and_pr(self, mocks: Mocks) -> None:
        mocks.pr_manager.merge_pull_request.return_value = _merge("refused", 405)
        mocks.poll_state.return_value = "clean"

        outcome = run_auto_merge(URL, _BRANCH, verified_sha=_SHA)

        assert outcome.label_id == "merge_failed"
        assert outcome.reason == "merge_failed"
        fields = _fields(outcome)
        assert fields["Branch"] == f"{_BRANCH} @ {_SHA[:7]}"
        assert fields["PR"] == "#7"
        assert fields["Mergeable state"] == "clean"
        mocks.assert_no_local_calls()

    def test_401_exception_is_merge_failed_with_branch(self, mocks: Mocks) -> None:
        mocks.pr_manager.merge_pull_request.side_effect = _github_error(401)

        outcome = run_auto_merge(URL, _BRANCH, verified_sha=_SHA)

        assert outcome.label_id == "merge_failed"
        assert outcome.reason == "merge_failed"
        fields = _fields(outcome)
        assert fields["Stage"] == "Auto-merge"
        assert fields["Branch"] == f"{_BRANCH} @ {_SHA[:7]}"
        mocks.assert_no_local_calls()

    def test_alert_check_failed_is_pr_created(self, mocks: Mocks) -> None:
        with patch(
            f"{_ALERTS}._wait_for_code_scanning", return_value="code-scanning failed"
        ):
            outcome = run_auto_merge(URL, _BRANCH, verified_sha=_SHA)

        assert outcome.label_id == "pr_created"
        assert outcome.reason == "alert_check_failed"
        assert outcome.comment_fields == ()
        mocks.pr_manager.merge_pull_request.assert_not_called()
        mocks.assert_no_local_calls()

    def test_open_alerts_is_pr_created(self, mocks: Mocks) -> None:
        mocks.pr_manager.get_pr_feedback.return_value = _feedback(
            alerts=[{"number": 1}]
        )

        outcome = run_auto_merge(URL, _BRANCH, verified_sha=_SHA)

        assert outcome.label_id == "pr_created"
        assert outcome.reason == "alerts_open"
        mocks.pr_manager.merge_pull_request.assert_not_called()
        mocks.assert_no_local_calls()


class TestCheckAlertGateRepoUrl:
    """A failed alert check is pr_created in repo-URL mode."""

    @pytest.fixture(name="pr_manager")
    def _pr_manager(self) -> Iterator[MagicMock]:
        pr_manager = MagicMock()
        pr_manager.get_pr_feedback.return_value = _feedback()
        with (
            patch(f"{_ALERTS}.PullRequestManager", return_value=pr_manager),
            patch(f"{_ALERTS}.CIResultsManager"),
            patch(f"{_ALERTS}._wait_for_code_scanning", return_value=None),
        ):
            yield pr_manager

    def test_failed_scanning_run(self, pr_manager: MagicMock) -> None:
        with patch(
            f"{_ALERTS}._wait_for_code_scanning", return_value="code-scanning failed"
        ):
            outcome = _check_alert_gate(URL, 7, _SHA)

        assert outcome is not None
        assert outcome.label_id == "pr_created"
        assert outcome.reason == "alert_check_failed"
        pr_manager.get_pr_feedback.assert_not_called()

    def test_raised_error(self, pr_manager: MagicMock) -> None:
        pr_manager.get_pr_feedback.side_effect = _github_error(500)

        outcome = _check_alert_gate(URL, 7, _SHA)

        assert outcome is not None
        assert outcome.label_id == "pr_created"
        assert outcome.reason == "alert_check_failed"

    def test_unavailable_alerts(self, pr_manager: MagicMock) -> None:
        feedback = _feedback()
        feedback["unavailable"] = {"alerts": _github_error(500)}
        pr_manager.get_pr_feedback.return_value = feedback

        outcome = _check_alert_gate(URL, 7, _SHA)

        assert outcome is not None
        assert outcome.label_id == "pr_created"
        assert outcome.reason == "alert_check_failed"

    def test_open_alerts(self, pr_manager: MagicMock) -> None:
        pr_manager.get_pr_feedback.return_value = _feedback(alerts=[{"number": 1}])

        outcome = _check_alert_gate(URL, 7, _SHA)

        assert outcome is not None
        assert outcome.label_id == "pr_created"
        assert outcome.reason == "alerts_open"
