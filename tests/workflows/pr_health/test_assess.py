"""Tests for the read-only PR-health assessment (assess.py)."""

import logging
from typing import Any, Literal
from unittest.mock import MagicMock

import pytest

from mcp_coder.mcp_workspace_github import (
    AlertData,
    BranchLookup,
    BranchLookupError,
    GitHubRateLimitError,
    IssueData,
    OpenPullRequest,
)
from mcp_coder.workflows.pr_health import assess
from mcp_coder.workflows.pr_health.assess import (
    PrHealth,
    assess_pr,
    escalation_target,
)
from tests.workflows.pr_health._review_comments_helpers import (
    ASSESS,
    CREATED_LABEL,
    REVIEW_LABEL,
    _assess,
    _comment,
    _empty_pr_feedback,
    _make_issue,
    _thread,
)
from tests.workflows.pr_health.test_checks import _make_pr

ISSUE_HELPERS = "mcp_coder.workflow_utils.issue_helpers"

ALERT: AlertData = {
    "number": 51,
    "rule_id": "py/sql-injection",
    "rule_description": "SQL injection",
    "message": "This query depends on user input",
    "path": "src/x.py",
    "line": 1,
}
FAILED = {"ci_status": "completed", "ci_conclusion": "failure"}


def _branch_cache(lookup: BranchLookup | Exception) -> MagicMock:
    branch_cache = MagicMock()
    if isinstance(lookup, Exception):
        branch_cache.lookup.side_effect = lookup
    else:
        branch_cache.lookup.return_value = lookup
    return branch_cache


def _pr_cache(pr: OpenPullRequest | None = None) -> MagicMock:
    pr_cache = MagicMock()
    pr_cache.find_pr.return_value = pr
    pr_cache.mergeable_state.return_value = "clean"
    pr_cache.ci_status.return_value = {"run": {}, "jobs": []}
    pr_cache.branch_ci_status.return_value = {"run": {}, "jobs": []}
    pr_cache.alerts.return_value = {"alerts": [], "skipped": None, "final": True}
    pr_cache.feedback.return_value = _empty_pr_feedback()
    pr_cache.label_events.return_value = []
    return pr_cache


def _call(
    issue: IssueData,
    branch_cache: MagicMock,
    pr_cache: MagicMock,
    **kwargs: Any,
) -> PrHealth:
    return assess_pr(
        issue,
        branch_cache=branch_cache,
        pr_cache=pr_cache,
        trusted=frozenset(),
        review_label_name=REVIEW_LABEL,
        created_label_name=CREATED_LABEL,
        first_hit_only=True,
        **kwargs,
    )


def _found(number: int = 1) -> MagicMock:
    return _branch_cache(BranchLookup("found", f"{number}-fix"))


class TestResolvePrTarget:
    """Branch and PR resolution at the start of assess_pr()."""

    def test_branch_lookup_raises_returns_no_branch(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A branch-lookup exception leaves branch None and logs a warning."""
        pr_cache = _pr_cache()

        with caplog.at_level(logging.WARNING, logger=ISSUE_HELPERS):
            health = _call(
                _make_issue(1), _branch_cache(BranchLookupError("boom")), pr_cache
            )

        assert health == PrHealth(1, lookup_error=("branch",))
        assert health.branch_status is None
        assert any(r.levelno == logging.WARNING for r in caplog.records)
        pr_cache.find_pr.assert_not_called()

    @pytest.mark.parametrize("status", ["ambiguous", "not_found"])
    def test_unresolved_branch_returns_no_branch(
        self, status: Literal["ambiguous", "not_found"]
    ) -> None:
        """No resolvable branch leaves branch None without a PR lookup."""
        pr_cache = _pr_cache()

        health = _call(_make_issue(2), _branch_cache(BranchLookup(status)), pr_cache)

        assert health == PrHealth(2, branch_status=status)
        pr_cache.find_pr.assert_not_called()

    def test_pr_lookup_raises_keeps_branch_and_checks_branch_ci(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A PR-lookup exception keeps the branch, logs, and checks branch CI."""
        pr_cache = _pr_cache()
        pr_cache.find_pr.side_effect = RuntimeError("boom")

        with caplog.at_level(logging.WARNING, logger=ASSESS):
            health = _call(
                _make_issue(3),
                _branch_cache(BranchLookup("found", "3-fix")),
                pr_cache,
            )

        assert health.branch == "3-fix"
        assert health.pr_number is None
        assert health.lookup_error == ("pr",)
        assert any(
            r.levelno == logging.WARNING
            and "Failed to look up PR for issue #3" in r.getMessage()
            for r in caplog.records
        )
        pr_cache.branch_ci_status.assert_called_once_with("3-fix")

    def test_pr_lookup_and_branch_ci_raise_record_pr_and_ci(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A failed PR lookup followed by a failed branch-CI lookup records both; no CI value."""
        pr_cache = _pr_cache()
        pr_cache.find_pr.side_effect = RuntimeError("boom")
        pr_cache.branch_ci_status.side_effect = RuntimeError("boom")

        with caplog.at_level(logging.WARNING, logger=ASSESS):
            health = _call(
                _make_issue(3), _branch_cache(BranchLookup("found", "3-fix")), pr_cache
            )

        assert health.lookup_error == ("pr", "ci")
        assert health.ci_status is None
        messages = [
            r.getMessage() for r in caplog.records if r.levelno == logging.WARNING
        ]
        assert any("Failed to look up PR for issue #3" in m for m in messages)
        assert any("Failed to check CI status for issue #3" in m for m in messages)

    def test_no_pr_returns_branch_only(self) -> None:
        """No PR for the branch: branch set, PR fields None."""
        health = _call(
            _make_issue(4), _branch_cache(BranchLookup("found", "4-fix")), _pr_cache()
        )

        assert health.branch == "4-fix"
        assert health.pr_number is None
        assert health.mergeable_state is None

    def test_pr_found_fills_pr_fields(self) -> None:
        """A found PR fills number, author, draft and base branch."""
        pr_cache = _pr_cache(_make_pr(7))

        health = _call(
            _make_issue(5), _branch_cache(BranchLookup("found", "5-fix")), pr_cache
        )

        assert health.branch == "5-fix"
        assert health.branch_status == "found"
        assert health.pr_number == 7
        assert health.head_sha == "abc123"
        assert health.pr_author == "owner"
        assert health.draft is False
        assert health.base_branch == "main"
        assert health.requested_reviewers == ()
        pr_cache.find_pr.assert_called_once_with("5-fix")


class TestCheckCi:
    """The CI check of assess_pr()."""

    @pytest.mark.parametrize(
        ("run", "failed"),
        [
            pytest.param({"status": "completed", "conclusion": "failure"}, True),
            pytest.param({"status": "completed", "conclusion": "success"}, False),
            pytest.param({"status": "in_progress", "conclusion": None}, False),
        ],
    )
    def test_without_pr_checks_branch_ci(
        self, run: dict[str, Any], failed: bool
    ) -> None:
        """Without a PR the status comes from the branch CI of the cache."""
        pr_cache = _pr_cache()
        pr_cache.branch_ci_status.return_value = {"run": run, "jobs": []}

        health = _call(
            _make_issue(123),
            _branch_cache(BranchLookup("found", "123-fix")),
            pr_cache,
        )

        assert health.ci_failed is failed
        assert health.ci_status == run["status"]
        assert health.ci_conclusion == run["conclusion"]
        pr_cache.branch_ci_status.assert_called_once_with("123-fix")
        pr_cache.ci_status.assert_not_called()

    def test_with_pr_uses_cache(self) -> None:
        """With an open PR the status comes from the PR's CI, not the branch's."""
        pr = _make_pr(123)
        pr_cache = _pr_cache(pr)
        pr_cache.ci_status.return_value = {
            "run": {"status": "completed", "conclusion": "failure"},
            "jobs": [],
        }
        issue = _make_issue(123)

        health = _call(issue, _branch_cache(BranchLookup("found", "123-fix")), pr_cache)

        assert health.ci_failed is True
        pr_cache.ci_status.assert_called_once_with(pr, issue)
        pr_cache.branch_ci_status.assert_not_called()

    def test_exception_leaves_ci_unchecked(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A branch-CI exception is logged and recorded; CI stays unchecked."""
        pr_cache = _pr_cache()
        pr_cache.branch_ci_status.side_effect = RuntimeError("boom")

        with caplog.at_level(logging.WARNING, logger=ASSESS):
            health = _call(
                _make_issue(123),
                _branch_cache(BranchLookup("found", "123-fix")),
                pr_cache,
            )

        assert health.ci_failed is None
        assert health.ci_status is None
        assert health.lookup_error == ("ci",)
        assert any(
            r.levelno == logging.WARNING
            and "Failed to check CI status for issue #123" in r.getMessage()
            for r in caplog.records
        )

    def test_no_runs_is_checked_none(self) -> None:
        """No CI runs: ci_status "none", not failed, not running."""
        health = _call(_make_issue(1), _found(), _pr_cache(_make_pr(1)))

        assert health.ci_status == "none"
        assert health.ci_failed is False
        assert health.ci_running is False

    def test_in_progress_run_is_running(self) -> None:
        """A run that has not completed is running."""
        pr_cache = _pr_cache(_make_pr(1))
        pr_cache.ci_status.return_value = {
            "run": {"status": "in_progress", "conclusion": None},
            "jobs": [],
        }

        health = _call(_make_issue(1), _found(), pr_cache)

        assert health.ci_running is True
        assert health.ci_failed is False


class TestCheckedState:
    """None / sentinel / lookup_error semantics of the PrHealth fields."""

    def test_dirty_pr_skips_later_checks(self) -> None:
        """First hit on a dirty PR: CI, alerts and feedback stay unchecked."""
        pr_cache = _pr_cache(_make_pr(1))
        pr_cache.mergeable_state.return_value = "dirty"

        health = _call(_make_issue(1), _found(), pr_cache)

        assert health.mergeable_state == "dirty"
        assert health.merge_conflict is True
        assert health.ci_status is None
        assert health.alerts is None
        assert health.trusted_feedback is None
        assert health.untrusted_feedback is None

    def test_failing_ci_skips_alerts_and_feedback(self) -> None:
        """First hit on failing CI: alerts and feedback stay unchecked."""
        pr_cache = _pr_cache(_make_pr(1))
        pr_cache.ci_status.return_value = {
            "run": {"status": "completed", "conclusion": "failure"},
            "jobs": [],
        }

        health = _call(_make_issue(1), _found(), pr_cache)

        assert health.ci_failed is True
        assert health.alerts is None
        assert health.alerts_final is None
        assert health.trusted_feedback is None
        assert health.untrusted_feedback is None

    def test_mergeable_state_none_is_unknown(self) -> None:
        """GitHub without an answer yet: "unknown", no merge conflict."""
        pr_cache = _pr_cache(_make_pr(1))
        pr_cache.mergeable_state.return_value = None

        health = _call(_make_issue(1), _found(), pr_cache)

        assert health.mergeable_state == "unknown"
        assert health.merge_conflict is False

    def test_clean_pr_has_no_lookup_error(self) -> None:
        """Every check passes: nothing recorded in lookup_error."""
        health = _call(_make_issue(1), _found(), _pr_cache(_make_pr(1)))

        assert health.lookup_error == ()
        assert health.trusted_feedback is False
        assert health.untrusted_feedback == ()

    @pytest.mark.parametrize(
        ("method", "check"),
        [
            ("mergeable_state", "merge_conflict"),
            ("ci_status", "ci"),
            ("alerts", "alerts"),
            ("feedback", "review_comments"),
        ],
    )
    def test_check_exception_records_lookup_error(
        self, method: str, check: str
    ) -> None:
        """A swallowed check exception names the check in lookup_error."""
        health, _ = _assess(errors={method: RuntimeError("boom")})

        assert health.lookup_error == (check,)

    def test_unavailable_feedback_records_feedback(self) -> None:
        """A non-empty ``unavailable`` section records "feedback"."""
        health, _ = _assess(
            _empty_pr_feedback(unavailable={"threads": RuntimeError("boom")})
        )

        assert health.lookup_error == ("feedback",)
        assert health.trusted_feedback is False

    def test_unavailable_feedback_recorded_on_trusted_thread_hit(self) -> None:
        """The trusted-thread early return keeps the "feedback" record."""
        health, _ = _assess(
            _empty_pr_feedback(
                unresolved_threads=[_thread()],
                unavailable={"comments": RuntimeError("boom")},
            )
        )

        assert health.trusted_feedback is True
        assert health.lookup_error == ("feedback",)

    @pytest.mark.parametrize(
        "method",
        [
            "find_pr",
            "mergeable_state",
            "ci_status",
            "alerts",
            "feedback",
            "label_events",
        ],
    )
    def test_rate_limit_propagates(self, method: str) -> None:
        """A rate limit from any pr_cache call propagates."""
        with pytest.raises(GitHubRateLimitError):
            _assess(
                _empty_pr_feedback(conversation_comments=[_comment(None)]),
                errors={method: GitHubRateLimitError("limited")},
            )


class TestLogLevel:
    """assess_pr logs its failures at the caller's log level."""

    def _run_failing(self, **kwargs: Any) -> None:
        for method in ("mergeable_state", "ci_status", "alerts", "feedback"):
            pr_cache = _pr_cache(_make_pr(1))
            getattr(pr_cache, method).side_effect = RuntimeError("boom")
            _call(_make_issue(1), _found(), pr_cache, **kwargs)
        pr_cache = _pr_cache()
        pr_cache.find_pr.side_effect = RuntimeError("boom")
        _call(_make_issue(1), _found(), pr_cache, **kwargs)
        _call(
            _make_issue(1), _branch_cache(BranchLookupError("boom")), pr_cache, **kwargs
        )

    @pytest.mark.parametrize(
        ("kwargs", "level"),
        [
            pytest.param({}, logging.WARNING, id="default"),
            pytest.param({"log_level": logging.DEBUG}, logging.DEBUG, id="debug"),
        ],
    )
    def test_failures_logged_at_level(
        self, caplog: pytest.LogCaptureFixture, kwargs: dict[str, Any], level: int
    ) -> None:
        """Every failure line is logged at ``log_level`` (default WARNING)."""
        with caplog.at_level(logging.DEBUG):
            self._run_failing(**kwargs)

        messages = [
            r.getMessage() for r in caplog.records if r.name in (ASSESS, ISSUE_HELPERS)
        ]
        assert messages == [
            "Failed to check merge conflict for issue #1: boom",
            "Failed to check CI status for issue #1: boom",
            "Failed to check alerts for issue #1: boom",
            "Failed to check review comments for issue #1: boom",
            "Failed to look up PR for issue #1: boom",
            "Branch lookup failed for issue #1: boom",
        ]
        assert {
            r.levelno for r in caplog.records if r.name in (ASSESS, ISSUE_HELPERS)
        } == {level}
        if level == logging.DEBUG:
            assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


class TestEscalationTarget:
    """The fixed rule table of escalation_target()."""

    @pytest.mark.parametrize(
        ("fields", "expected"),
        [
            pytest.param({}, None, id="nothing-checked"),
            pytest.param({"mergeable_state": "dirty"}, "merge_conflict", id="dirty"),
            pytest.param({"mergeable_state": "clean"}, None, id="clean"),
            pytest.param(FAILED, "failing_ci", id="ci-failed"),
            pytest.param(
                {"ci_status": "completed", "ci_conclusion": "success"},
                None,
                id="ci-success",
            ),
            pytest.param(
                {"ci_status": "in_progress", "ci_conclusion": None},
                None,
                id="ci-running",
            ),
            pytest.param(
                {"alerts": (ALERT,), "alerts_final": True},
                "pr_review_comments",
                id="alerts-final",
            ),
            pytest.param(
                {"alerts": (ALERT,), "alerts_final": False}, None, id="alerts-not-final"
            ),
            pytest.param({"alerts": (), "alerts_final": True}, None, id="no-alerts"),
            pytest.param(
                {"trusted_feedback": True}, "pr_review_comments", id="trusted-feedback"
            ),
            pytest.param(
                {"trusted_feedback": False, "untrusted_feedback": (_thread(),)},
                None,
                id="untrusted-feedback-only",
            ),
            pytest.param(
                {"mergeable_state": "dirty", **FAILED},
                "merge_conflict",
                id="conflict-beats-ci",
            ),
            pytest.param(
                {**FAILED, "alerts": (ALERT,), "alerts_final": True},
                "failing_ci",
                id="ci-beats-alerts",
            ),
            pytest.param(
                {"alerts": (ALERT,), "alerts_final": True, "trusted_feedback": True},
                "pr_review_comments",
                id="alerts-and-feedback",
            ),
        ],
    )
    def test_target(self, fields: dict[str, Any], expected: str | None) -> None:
        """Each verdict maps to its label id, in the fixed order."""
        assert escalation_target(PrHealth(1, **fields)) == expected

    def test_unchecked_verdicts_are_none(self) -> None:
        """Unchecked raw values give None verdicts."""
        health = PrHealth(1)

        assert health.merge_conflict is None
        assert health.ci_failed is None
        assert health.untrusted_logins is None


def test_assess_writes_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    """assess has no write path: no IssueManager, label update or cache write.

    The writers are patched in the assess namespace, where a module-level
    import would be looked up, and the caches it is handed may only be read.
    """
    writers = (
        "IssueManager",
        "update_workflow_label",
        "update_issue_labels_in_cache",
    )
    for name in writers:
        assert not hasattr(assess, name)
    mocks = {name: MagicMock() for name in writers}
    for name, mock in mocks.items():
        monkeypatch.setattr(assess, name, mock, raising=False)
    branch_cache = _found()
    pr_cache = _pr_cache(_make_pr(1))
    pr_cache.mergeable_state.return_value = "dirty"
    pr_cache.feedback.return_value = _empty_pr_feedback(
        unresolved_threads=[_thread()], conversation_comments=[_comment(None)]
    )

    health = assess_pr(
        _make_issue(1),
        branch_cache=branch_cache,
        pr_cache=pr_cache,
        trusted=frozenset(),
        review_label_name=REVIEW_LABEL,
        created_label_name=CREATED_LABEL,
        first_hit_only=False,
    )

    assert escalation_target(health) == "merge_conflict"
    assert health.trusted_feedback is True
    for mock in mocks.values():
        mock.assert_not_called()
    assert {call[0] for call in branch_cache.method_calls} == {"lookup"}
    assert {call[0] for call in pr_cache.method_calls} == {
        "find_pr",
        "mergeable_state",
        "ci_status",
        "alerts",
        "feedback",
        "label_events",
    }
