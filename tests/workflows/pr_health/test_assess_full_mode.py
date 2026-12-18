"""Tests for the full mode of assess_pr() (``first_hit_only=False``) and ``approved``."""

from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.mcp_workspace_github import AlertData, BranchLookup
from mcp_coder.workflows.pr_health.assess import (
    PrHealth,
    assess_pr,
    escalation_target,
)
from tests.workflows.pr_health._review_comments_helpers import (
    AFTER_WATERMARK,
    BEFORE_WATERMARK,
    CREATED_LABEL,
    PR,
    REVIEW_LABEL,
    WATERMARK_EVENTS,
    _assess,
    _comment,
    _empty_pr_feedback,
    _make_issue,
    _make_pr,
    _review,
    _thread,
)

ALERT: AlertData = {
    "number": 51,
    "rule_id": "py/sql-injection",
    "rule_description": "SQL injection",
    "message": "This query depends on user input",
    "path": "src/x.py",
    "line": 1,
}


def _approval(author: str = "reviewer", association: str = "MEMBER") -> dict[str, Any]:
    return {
        "author": author,
        "author_association": association,
        "submitted_at": "2024-07-01T00:00:00+00:00",
    }


def _unhealthy(first_hit_only: bool) -> tuple[PrHealth, MagicMock]:
    """Assess a dirty PR with failing CI, final alerts and mixed feedback."""
    pr_cache = MagicMock()
    pr_cache.find_pr.return_value = PR
    pr_cache.mergeable_state.return_value = "dirty"
    pr_cache.ci_status.return_value = {
        "run": {"status": "completed", "conclusion": "failure"},
        "jobs": [],
    }
    pr_cache.alerts.return_value = {"alerts": [ALERT], "skipped": None, "final": True}
    pr_cache.feedback.return_value = _empty_pr_feedback(
        unresolved_threads=[_thread()],
        conversation_comments=[_comment(None, author="stranger", association="NONE")],
        approvals=[_approval()],
    )
    pr_cache.label_events.return_value = []
    branch_cache = MagicMock()
    branch_cache.lookup.return_value = BranchLookup("found", "1-fix")

    health = assess_pr(
        _make_issue(20),
        branch_cache=branch_cache,
        pr_cache=pr_cache,
        trusted=frozenset(),
        review_label_name=REVIEW_LABEL,
        created_label_name=CREATED_LABEL,
        first_hit_only=first_hit_only,
    )
    return health, pr_cache


class TestFullMode:
    """``first_hit_only=False`` runs every check that applies."""

    def test_full_mode_fills_every_field(self) -> None:
        """All checks run; the escalation order still picks the merge conflict."""
        health, pr_cache = _unhealthy(first_hit_only=False)

        assert health.branch == "1-fix"
        assert health.branch_status == "found"
        assert health.pr_number == 1
        assert health.head_sha == "abc123"
        assert health.draft is False
        assert health.base_branch == "main"
        assert health.mergeable_state == "dirty"
        assert health.merge_conflict is True
        assert health.ci_status == "completed"
        assert health.ci_conclusion == "failure"
        assert health.ci_failed is True
        assert health.ci_running is False
        assert health.author_trusted is True
        assert health.alerts == (ALERT,)
        assert health.alerts_final is True
        assert health.trusted_feedback is True
        assert health.untrusted_logins == ("stranger",)
        assert health.approved is True
        assert health.lookup_error == ()
        assert escalation_target(health) == "merge_conflict"
        pr_cache.label_events.assert_called_once()

    def test_first_hit_mode_stops_at_merge_conflict(self) -> None:
        """The same PR in first-hit mode checks only the merge conflict."""
        health, pr_cache = _unhealthy(first_hit_only=True)

        assert health.mergeable_state == "dirty"
        assert health.head_sha == "abc123"
        assert health.ci_status is None
        assert health.ci_conclusion is None
        assert health.author_trusted is None
        assert health.alerts is None
        assert health.alerts_final is None
        assert health.trusted_feedback is None
        assert health.untrusted_feedback is None
        assert health.approved is None
        assert escalation_target(health) == "merge_conflict"
        pr_cache.ci_status.assert_not_called()
        pr_cache.alerts.assert_not_called()
        pr_cache.feedback.assert_not_called()

    def test_trusted_thread_without_dated_items_skips_label_events(self) -> None:
        """A trusted thread doesn't end the check; untrusted threads are still kept."""
        stranger_thread = _thread("stranger", "NONE")
        health, pr_cache = _assess(
            _empty_pr_feedback(unresolved_threads=[_thread(), stranger_thread]),
            first_hit_only=False,
        )

        assert health.trusted_feedback is True
        assert health.untrusted_feedback == (stranger_thread,)
        assert health.untrusted_logins == ("stranger",)
        pr_cache.label_events.assert_not_called()

    def test_trusted_thread_with_dated_items_fetches_label_events(self) -> None:
        """With dated items, the watermark is read even after a trusted thread."""
        health, pr_cache = _assess(
            _empty_pr_feedback(
                unresolved_threads=[_thread()],
                conversation_comments=[
                    _comment(None, author="stranger", association="NONE")
                ],
            ),
            first_hit_only=False,
        )

        assert health.trusted_feedback is True
        assert health.untrusted_logins == ("stranger",)
        pr_cache.label_events.assert_called_once()

    def test_untrusted_pr_author_skips_alerts_and_feedback(self) -> None:
        """The trust gate applies in full mode too."""
        health, pr_cache = _assess(
            _empty_pr_feedback(approvals=[_approval()]),
            pr=_make_pr("stranger", "NONE"),
            first_hit_only=False,
        )

        assert health.author_trusted is False
        assert health.pr_author == "stranger"
        assert health.ci_status == "completed"
        assert health.alerts is None
        assert health.trusted_feedback is None
        assert health.untrusted_feedback is None
        assert health.approved is None
        pr_cache.alerts.assert_not_called()
        pr_cache.feedback.assert_not_called()


def _assess_ci_alerts(
    *,
    pr_found: bool,
    run: dict[str, Any] | None,
    alerts: dict[str, Any] | None = None,
) -> PrHealth:
    """Assess a clean issue whose CI status carries ``run`` (None = no key).

    ``pr_found`` False assesses the branch CI without a PR.
    """
    status: dict[str, Any] = {"jobs": []}
    if run is not None:
        status["run"] = run
    pr_cache = MagicMock()
    pr_cache.find_pr.return_value = PR if pr_found else None
    pr_cache.mergeable_state.return_value = "clean"
    pr_cache.ci_status.return_value = status
    pr_cache.branch_ci_status.return_value = status
    pr_cache.alerts.return_value = alerts or {
        "alerts": [],
        "skipped": None,
        "final": True,
    }
    pr_cache.feedback.return_value = _empty_pr_feedback()
    pr_cache.label_events.return_value = []
    branch_cache = MagicMock()
    branch_cache.lookup.return_value = BranchLookup("found", "1-fix")
    return assess_pr(
        _make_issue(20),
        branch_cache=branch_cache,
        pr_cache=pr_cache,
        trusted=frozenset(),
        review_label_name=REVIEW_LABEL,
        created_label_name=CREATED_LABEL,
        first_hit_only=False,
    )


RUN_URL = "https://github.com/owner/repo/actions/runs/42"


class TestCiRunUrl:
    """``ci_run_url`` is the newest run's ``url``, with a PR or for the branch."""

    @pytest.mark.parametrize("pr_found", [True, False], ids=["pr", "branch"])
    def test_run_url_is_recorded(self, pr_found: bool) -> None:
        """The run's url is kept with a PR and for branch CI."""
        run = {"status": "completed", "conclusion": "failure", "url": RUN_URL}

        health = _assess_ci_alerts(pr_found=pr_found, run=run)

        assert health.ci_run_url == RUN_URL
        assert health.ci_failed is True

    @pytest.mark.parametrize(
        "run",
        [
            pytest.param(None, id="no-run"),
            pytest.param({"status": "completed", "conclusion": "success"}, id="no-url"),
            pytest.param(
                {"status": "completed", "conclusion": "success", "url": ""},
                id="empty-url",
            ),
        ],
    )
    @pytest.mark.parametrize("pr_found", [True, False], ids=["pr", "branch"])
    def test_missing_url_is_none(
        self, run: dict[str, Any] | None, pr_found: bool
    ) -> None:
        """No run, no url or an empty url give None."""
        health = _assess_ci_alerts(pr_found=pr_found, run=run)

        assert health.ci_run_url is None
        assert health.ci_status is not None


class TestCiRunCount:
    """``ci_run_count`` is the number of ``run_ids`` the aggregate covers."""

    @pytest.mark.parametrize(
        ("run_ids", "expected"),
        [([7], 1), ([7, 8, 9], 3)],
        ids=["one", "three"],
    )
    @pytest.mark.parametrize("pr_found", [True, False], ids=["pr", "branch"])
    def test_count_from_run_ids(
        self, run_ids: list[int], expected: int, pr_found: bool
    ) -> None:
        """The count is the length of ``run_ids``, with a PR and for branch CI."""
        run = {"status": "completed", "conclusion": "failure", "run_ids": run_ids}

        health = _assess_ci_alerts(pr_found=pr_found, run=run)

        assert health.ci_run_count == expected

    @pytest.mark.parametrize(
        "run",
        [
            pytest.param(None, id="no-run"),
            pytest.param({"status": "completed", "conclusion": "success"}, id="no-ids"),
            pytest.param(
                {"status": "completed", "conclusion": "success", "run_ids": []},
                id="empty-ids",
            ),
        ],
    )
    def test_missing_run_ids_is_none(self, run: dict[str, Any] | None) -> None:
        """No run, no ``run_ids`` or an empty list give None."""
        health = _assess_ci_alerts(pr_found=True, run=run)

        assert health.ci_run_count is None
        assert health.ci_status is not None


class TestAlertsSkipped:
    """``alerts_skipped`` mirrors ``AlertsResult.skipped``."""

    @pytest.mark.parametrize(
        ("skipped", "expected"),
        [
            pytest.param(403, 403, id="forbidden"),
            pytest.param(404, 404, id="not-found"),
            pytest.param(None, None, id="checked"),
        ],
    )
    def test_skipped(self, skipped: int | None, expected: int | None) -> None:
        """A skipped result keeps its HTTP status; a normal result gives None."""
        health = _assess_ci_alerts(
            pr_found=True,
            run={"status": "completed", "conclusion": "success"},
            alerts={"alerts": [], "skipped": skipped, "final": True},
        )

        assert health.alerts_skipped == expected
        assert health.alerts == ()


def _counts(health: PrHealth) -> tuple[int | None, int | None, int | None]:
    return (
        health.trusted_threads,
        health.trusted_changes_requested,
        health.trusted_comments,
    )


class TestReviewCounts:
    """The trusted counts behind ``trusted_feedback``."""

    def test_counts_follow_trust_and_watermark(self) -> None:
        """Untrusted, pre-watermark and ❌-marked items are not counted."""
        stranger_thread = _thread("stranger", "NONE")
        health, _ = _assess(
            _empty_pr_feedback(
                unresolved_threads=[_thread(), _thread("other"), stranger_thread],
                changes_requested=[
                    _review(AFTER_WATERMARK),
                    _review(BEFORE_WATERMARK),
                ],
                conversation_comments=[
                    _comment(AFTER_WATERMARK),
                    _comment(AFTER_WATERMARK, "❌ automated note", 2),
                ],
            ),
            events=WATERMARK_EVENTS,
            first_hit_only=False,
        )

        assert _counts(health) == (2, 1, 1)
        assert health.trusted_feedback is True
        assert health.untrusted_feedback == (stranger_thread,)
        assert health.review_watermark == "2024-06-01T00:00:00+00:00"

    def test_no_review_round_leaves_watermark_none(self) -> None:
        """Without a review round every standing item counts; no watermark."""
        health, _ = _assess(
            _empty_pr_feedback(
                changes_requested=[_review(BEFORE_WATERMARK)],
                conversation_comments=[_comment(BEFORE_WATERMARK)],
            ),
            first_hit_only=False,
        )

        assert _counts(health) == (0, 1, 1)
        assert health.review_watermark is None

    def test_no_trusted_feedback_counts_zero(self) -> None:
        """Only untrusted feedback: every count is 0."""
        health, _ = _assess(
            _empty_pr_feedback(
                unresolved_threads=[_thread("stranger", "NONE")],
                conversation_comments=[
                    _comment(None, author="stranger", association="NONE")
                ],
            ),
            first_hit_only=False,
        )

        assert _counts(health) == (0, 0, 0)
        assert health.trusted_feedback is False

    @pytest.mark.parametrize("first_hit_only", [True, False])
    def test_clean_pr_counts_zero(self, first_hit_only: bool) -> None:
        """No feedback at all: counts 0 in both modes."""
        health, _ = _assess(first_hit_only=first_hit_only)

        assert _counts(health) == (0, 0, 0)
        assert health.trusted_feedback is False

    def test_first_hit_trusted_thread_leaves_counts_none(self) -> None:
        """The first-hit early exit on a trusted thread sets no counts."""
        health, _ = _assess(
            _empty_pr_feedback(unresolved_threads=[_thread()]), first_hit_only=True
        )

        assert health.trusted_feedback is True
        assert _counts(health) == (None, None, None)


class TestApproved:
    """``approved`` from the trusted reviewers' approvals and standing reviews."""

    @pytest.mark.parametrize(
        ("overrides", "first_hit_only", "expected"),
        [
            pytest.param({}, False, None, id="no-approvals-key"),
            pytest.param(
                {"approvals": [_approval()]}, False, True, id="trusted-approval"
            ),
            pytest.param(
                {"approvals": [_approval("stranger", "NONE")]},
                False,
                False,
                id="only-untrusted-approval",
            ),
            pytest.param(
                {
                    "approvals": [_approval()],
                    "changes_requested": [_review(None)],
                },
                False,
                False,
                id="trusted-changes-requested-blocks",
            ),
            pytest.param(
                {
                    "approvals": [_approval()],
                    "changes_requested": [
                        _review(None, author="stranger", association="NONE")
                    ],
                },
                False,
                True,
                id="untrusted-changes-requested-ignored",
            ),
            pytest.param({"approvals": []}, False, False, id="empty-approvals"),
            pytest.param(
                {"approvals": [], "unavailable": {"threads": RuntimeError()}},
                False,
                None,
                id="reviews-unavailable",
            ),
            pytest.param({"approvals": [_approval()]}, True, None, id="first-hit-mode"),
        ],
    )
    def test_approved(
        self,
        overrides: dict[str, Any],
        first_hit_only: bool,
        expected: bool | None,
    ) -> None:
        """``approved`` follows the rule table; first-hit mode leaves it None."""
        health, _ = _assess(
            _empty_pr_feedback(**overrides), first_hit_only=first_hit_only
        )

        assert health.approved is expected
