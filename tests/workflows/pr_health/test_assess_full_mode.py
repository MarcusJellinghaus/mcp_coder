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
    CREATED_LABEL,
    PR,
    REVIEW_LABEL,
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
        ci_manager=MagicMock(),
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
