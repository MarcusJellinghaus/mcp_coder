"""Tests for the merge check and merge attempt shared by all merge callers."""

import logging
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, call, patch

import pytest
from requests.exceptions import RetryError

from mcp_coder.mcp_workspace_github import GithubException, GitHubRateLimitError
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.constants import CI_POLL_INTERVAL_SECONDS
from mcp_coder.workflow_steps.merge_alerts import AlertGateResult
from mcp_coder.workflow_steps.merge_check import (
    MergeCheck,
    check_ci_on_sha,
    check_merge,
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


_RESET = datetime(2026, 1, 1, tzinfo=UTC)


class _Calls:
    """Patched collaborators of check_merge."""

    def __init__(
        self, ci: MagicMock, gate: MagicMock, poll: MagicMock, head: MagicMock
    ) -> None:
        self.ci = ci
        self.gate = gate
        self.poll = poll
        self.head = head


@pytest.fixture(name="calls")
def _calls_fixture() -> Iterator[_Calls]:
    """Patch the four collaborators with a ready-path default."""
    feedback = _feedback()
    with (
        patch(f"{_MODULE}.check_ci_on_sha", return_value="green") as ci,
        patch(
            f"{_MODULE}.run_alert_gate",
            return_value=AlertGateResult("clear", None, feedback),  # type: ignore[arg-type]
        ) as gate,
        patch(f"{_MODULE}.poll_mergeable_state", return_value="clean") as poll,
        patch(f"{_MODULE}.pr_head_sha", return_value=_SHA) as head,
    ):
        yield _Calls(ci, gate, poll, head)


class TestCheckMerge:
    """The shared merge check: CI, alert gate, mergeable state, head check."""

    def test_ready_carries_feedback_and_state(self, calls: _Calls) -> None:
        check = check_merge(_PROJECT, _BRANCH, 7, _SHA, judge_mergeable=True)

        assert check == MergeCheck(
            feedback=calls.gate.return_value.feedback, mergeable_state="clean"
        )
        assert check.ready
        calls.gate.assert_called_once_with(_PROJECT, 7, _SHA)
        calls.poll.assert_called_once_with(_PROJECT, _BRANCH)
        calls.head.assert_called_once_with(_PROJECT, _BRANCH)

    def test_no_wait_ci_skips_ci_poll(self, calls: _Calls) -> None:
        check = check_merge(_PROJECT, _BRANCH, 7, _SHA)

        assert check.ready
        calls.ci.assert_not_called()

    def test_wait_ci_green_polls_ci(self, calls: _Calls) -> None:
        check = check_merge(_PROJECT, _BRANCH, 7, _SHA, wait_ci=True)

        assert check.ready
        calls.ci.assert_called_once_with(_PROJECT, _BRANCH, _SHA)

    @pytest.mark.parametrize(
        ("verdict", "reason"),
        [
            pytest.param("failed", "ci_failed", id="failed"),
            pytest.param("soft", "ci_not_green", id="soft"),
        ],
    )
    def test_ci_not_green_stops_before_gate(
        self, calls: _Calls, verdict: str, reason: str
    ) -> None:
        calls.ci.return_value = verdict

        check = check_merge(_PROJECT, _BRANCH, 7, _SHA, wait_ci=True)

        assert check == MergeCheck(reason)  # type: ignore[arg-type]
        assert not check.ready
        calls.gate.assert_not_called()

    def test_sha_none_after_ci_is_pr_changed(self, calls: _Calls) -> None:
        check = check_merge(_PROJECT, _BRANCH, 7, None, wait_ci=True)

        assert check == MergeCheck("pr_changed")
        calls.ci.assert_called_once_with(_PROJECT, _BRANCH, None)
        calls.gate.assert_not_called()

    @pytest.mark.parametrize(
        ("verdict", "reason"),
        [
            pytest.param("check_failed", "alert_check_failed", id="check_failed"),
            pytest.param("alerts", "alerts_open", id="alerts"),
            pytest.param("rate_limited", "rate_limited", id="rate_limited"),
        ],
    )
    def test_alert_verdict_maps_to_reason(
        self, calls: _Calls, verdict: str, reason: str
    ) -> None:
        feedback = _feedback(threads=[THREAD])
        calls.gate.return_value = AlertGateResult(
            verdict,  # type: ignore[arg-type]
            "why",
            feedback,  # type: ignore[arg-type]
            rate_limit_reset=_RESET,
        )

        check = check_merge(_PROJECT, _BRANCH, 7, _SHA, judge_mergeable=True)

        assert check == MergeCheck(
            reason,  # type: ignore[arg-type]
            detail="why",
            feedback=feedback,  # type: ignore[arg-type]
            rate_limit_reset=_RESET,
        )
        calls.poll.assert_not_called()
        calls.head.assert_not_called()

    def test_no_judge_mergeable_skips_poll(self, calls: _Calls) -> None:
        check = check_merge(_PROJECT, _BRANCH, 7, _SHA)

        assert check.ready
        assert check.mergeable_state is None
        calls.poll.assert_not_called()

    @pytest.mark.parametrize(
        ("state", "reason"),
        [
            pytest.param("dirty", "dirty", id="dirty"),
            pytest.param("behind", "behind", id="behind"),
            pytest.param("blocked", "not_mergeable", id="blocked"),
            pytest.param(None, "not_mergeable", id="unknown"),
        ],
    )
    def test_mergeable_state_not_ready(
        self, calls: _Calls, state: str | None, reason: str
    ) -> None:
        calls.poll.return_value = state

        check = check_merge(_PROJECT, _BRANCH, 7, _SHA, judge_mergeable=True)

        assert check == MergeCheck(
            reason,  # type: ignore[arg-type]
            feedback=calls.gate.return_value.feedback,
            mergeable_state=state,
        )
        calls.head.assert_not_called()

    def test_head_moved_after_gate_is_pr_changed(self, calls: _Calls) -> None:
        calls.head.return_value = _OTHER_SHA

        check = check_merge(_PROJECT, _BRANCH, 7, _SHA, judge_mergeable=True)

        assert check == MergeCheck(
            "pr_changed",
            feedback=calls.gate.return_value.feedback,
            mergeable_state="clean",
        )

    @pytest.mark.parametrize(
        ("feedback", "reason"),
        [
            pytest.param(_feedback(threads=[THREAD]), "threads", id="threads"),
            pytest.param(
                _feedback(changes_requested=[CHANGES]),
                "changes_requested",
                id="changes_requested",
            ),
        ],
    )
    def test_review_blocks(
        self, calls: _Calls, feedback: dict[str, Any], reason: str
    ) -> None:
        calls.gate.return_value = AlertGateResult("clear", None, feedback)  # type: ignore[arg-type]

        check = check_merge(_PROJECT, _BRANCH, 7, _SHA, judge_mergeable=True)

        assert check == MergeCheck(
            reason,  # type: ignore[arg-type]
            feedback=feedback,  # type: ignore[arg-type]
            mergeable_state="clean",
        )
        calls.head.assert_not_called()

    def test_unreadable_threads_is_review_read_failed(self, calls: _Calls) -> None:
        feedback = _feedback(
            unavailable={"threads": GithubException(500, {"message": "x"}, None)}
        )
        calls.gate.return_value = AlertGateResult("clear", None, feedback)  # type: ignore[arg-type]

        check = check_merge(_PROJECT, _BRANCH, 7, _SHA)

        assert check.reason == "review_read_failed"
        assert check.detail is not None and "500" in check.detail
        assert check.feedback is feedback
        calls.head.assert_not_called()

    @pytest.mark.parametrize("section", ["threads", "comments"])
    def test_review_rate_limit_raises(self, calls: _Calls, section: str) -> None:
        feedback = _feedback(unavailable={section: RetryError("retries exhausted")})
        calls.gate.return_value = AlertGateResult("clear", None, feedback)  # type: ignore[arg-type]

        with pytest.raises(GitHubRateLimitError):
            check_merge(_PROJECT, _BRANCH, 7, _SHA)

        calls.head.assert_not_called()

    def test_review_blocks_before_head_check(self, calls: _Calls) -> None:
        feedback = _feedback(threads=[THREAD])
        calls.gate.return_value = AlertGateResult("clear", None, feedback)  # type: ignore[arg-type]
        calls.head.return_value = _OTHER_SHA

        check = check_merge(_PROJECT, _BRANCH, 7, _SHA)

        assert check.reason == "threads"
        calls.head.assert_not_called()

    def test_mergeable_state_wins_over_review(self, calls: _Calls) -> None:
        feedback = _feedback(threads=[THREAD])
        calls.gate.return_value = AlertGateResult("clear", None, feedback)  # type: ignore[arg-type]
        calls.poll.return_value = "dirty"

        check = check_merge(_PROJECT, _BRANCH, 7, _SHA, judge_mergeable=True)

        assert check.reason == "dirty"

    def test_review_block_logs_no_output_line(
        self, calls: _Calls, caplog: pytest.LogCaptureFixture
    ) -> None:
        feedback = _feedback(threads=[THREAD])
        calls.gate.return_value = AlertGateResult("clear", None, feedback)  # type: ignore[arg-type]

        with caplog.at_level(logging.DEBUG):
            check_merge(_PROJECT, _BRANCH, 7, _SHA)

        assert not [r for r in caplog.records if r.levelno == OUTPUT]

    @pytest.mark.parametrize(
        "exc",
        [
            pytest.param(GitHubRateLimitError("limit"), id="rate_limit"),
            pytest.param(
                GithubException(401, {"message": "bad creds"}, None), id="auth_401"
            ),
        ],
    )
    def test_gate_exception_propagates(self, calls: _Calls, exc: Exception) -> None:
        calls.gate.side_effect = exc

        with pytest.raises(type(exc)):
            check_merge(_PROJECT, _BRANCH, 7, _SHA)


_ALERTS = "mcp_coder.workflow_steps.merge_alerts"
_REF = "refs/pull/7/head"
SUCCESS = _run()
IN_PROGRESS = _run(status="in_progress", conclusion=None)
OLD_RUN = _run(_OTHER_SHA)
NO_RUN: dict[str, Any] = {"run": {}, "jobs": []}
LOOKUP_FAILED: dict[str, Any] = {"run": {}, "jobs": [], "lookup_failed": True}


class _GateMocks:
    """Patched collaborators of the real alert gate inside check_merge."""

    def __init__(
        self, pr_manager: MagicMock, ci_manager: MagicMock, sleep: MagicMock
    ) -> None:
        self.pr_manager = pr_manager
        self.ci_manager = ci_manager
        self.sleep = sleep


@pytest.fixture(name="real_gate")
def _real_gate_fixture() -> Iterator[_GateMocks]:
    """Run check_merge with the alert gate not patched."""
    pr_manager = MagicMock()
    pr_manager.get_pr_feedback.return_value = _feedback()
    with (
        patch(f"{_ALERTS}.PullRequestManager", return_value=pr_manager),
        patch(f"{_ALERTS}.CIResultsManager") as ci_cls,
        patch(f"{_ALERTS}.time.sleep") as sleep,
        patch(f"{_MODULE}.pr_head_sha", return_value=_SHA),
    ):
        ci_cls.return_value.get_latest_ci_status.return_value = SUCCESS
        yield _GateMocks(pr_manager, ci_cls.return_value, sleep)


class TestCheckMergeRealGate:
    """check_merge with the real alert gate: CodeQL wait and alerts read."""

    @pytest.mark.parametrize(
        "polls",
        [
            pytest.param([SUCCESS], id="success_at_once"),
            pytest.param([IN_PROGRESS, SUCCESS], id="in_progress_then_success"),
            pytest.param([IN_PROGRESS] * 20 + [SUCCESS], id="success_on_last_poll"),
            pytest.param([OLD_RUN, SUCCESS], id="older_sha_then_success"),
            pytest.param(
                [_run(_OTHER_SHA, conclusion="failure"), SUCCESS],
                id="older_sha_failure_is_ignored",
            ),
            pytest.param([NO_RUN, SUCCESS], id="no_run_then_success"),
            pytest.param([NO_RUN] * 8, id="no_run_on_8_polls"),
            pytest.param([OLD_RUN] * 8, id="older_sha_on_8_polls"),
            pytest.param([LOOKUP_FAILED, SUCCESS], id="one_lookup_failed"),
            pytest.param(
                [LOOKUP_FAILED, LOOKUP_FAILED, IN_PROGRESS] * 2 + [SUCCESS],
                id="lookup_failed_count_resets",
            ),
        ],
    )
    def test_goes_on_to_read_alerts(
        self, real_gate: _GateMocks, polls: list[dict[str, Any]]
    ) -> None:
        real_gate.ci_manager.get_latest_ci_status.side_effect = polls

        assert check_merge(_PROJECT, _BRANCH, 7, _SHA).ready

        assert real_gate.ci_manager.get_latest_ci_status.call_args_list == (
            [call(_REF)] * len(polls)
        )
        assert real_gate.sleep.call_args_list == (
            [call(CI_POLL_INTERVAL_SECONDS)] * (len(polls) - 1)
        )
        real_gate.pr_manager.get_pr_feedback.assert_called_once_with(7)

    def test_no_run_logs_warning(
        self, real_gate: _GateMocks, caplog: pytest.LogCaptureFixture
    ) -> None:
        real_gate.ci_manager.get_latest_ci_status.side_effect = [NO_RUN] * 8

        with caplog.at_level(logging.WARNING, logger=_ALERTS):
            check_merge(_PROJECT, _BRANCH, 7, _SHA)

        assert any(
            record.levelno == logging.WARNING and "code-scanning run" in record.message
            for record in caplog.records
        )

    @pytest.mark.parametrize(
        ("section", "reason"),
        [
            pytest.param("threads", "review_read_failed", id="threads"),
            pytest.param("comments", None, id="comments"),
        ],
    )
    def test_other_unavailable_section(
        self, real_gate: _GateMocks, section: str, reason: str | None
    ) -> None:
        real_gate.pr_manager.get_pr_feedback.return_value = _feedback(
            unavailable={section: RuntimeError("boom")}
        )

        assert check_merge(_PROJECT, _BRANCH, 7, _SHA).reason == reason

    @pytest.mark.parametrize(
        ("exc", "status_text"),
        [
            pytest.param(
                GithubException(403, {"message": "nope"}, None), "status 403", id="403"
            ),
            pytest.param(
                GithubException(404, {"message": "nope"}, None), "status 404", id="404"
            ),
            pytest.param(RuntimeError("no status"), "status None", id="no_status"),
        ],
    )
    def test_skipped_is_ready_with_warning(
        self,
        real_gate: _GateMocks,
        caplog: pytest.LogCaptureFixture,
        exc: Exception,
        status_text: str,
    ) -> None:
        real_gate.pr_manager.get_pr_feedback.return_value = {
            **_feedback(),
            "skipped": {"alerts": exc},
        }

        with caplog.at_level(logging.WARNING, logger=_ALERTS):
            check = check_merge(_PROJECT, _BRANCH, 7, _SHA)

        assert check.ready
        assert (
            f"alerts not checked ({status_text}); the token may lack "
            "`Code scanning alerts: Read`, or code scanning is not enabled"
            in caplog.messages
        )
