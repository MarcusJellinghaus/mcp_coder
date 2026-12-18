"""Tests for assess_open_pr(): the PR-health assessment of a PR without an issue."""

import logging
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.mcp_workspace_github import OpenPullRequest
from mcp_coder.workflows.pr_health.assess import PrHealth, assess_open_pr
from tests.workflows.pr_health._review_comments_helpers import (
    AFTER_WATERMARK,
    ASSESS,
    BEFORE_WATERMARK,
    PR,
    _comment,
    _empty_pr_feedback,
    _make_pr,
    _review,
    _thread,
    _warning_messages,
)

HANDLED_AT = "2024-06-01T00:00:00+00:00"


def _approval(author: str = "reviewer", association: str = "MEMBER") -> dict[str, Any]:
    return {
        "author": author,
        "author_association": association,
        "submitted_at": "2024-07-01T00:00:00+00:00",
    }


def _assess_open(
    feedback: dict[str, Any] | None = None,
    *,
    pr: OpenPullRequest | None = None,
    errors: dict[str, Exception] | None = None,
    mergeable_state: str = "clean",
    handled_at: str | None = None,
) -> tuple[PrHealth, MagicMock]:
    """Run ``assess_open_pr`` against a clean ``PullRequestCache`` mock.

    ``errors`` maps a ``pr_cache`` method name to the exception it raises;
    ``handled_at`` is passed through to ``assess_open_pr``.

    Returns:
        ``(health, pr_cache)``.
    """
    pr_cache = MagicMock()
    pr_cache.mergeable_state.return_value = mergeable_state
    pr_cache.ci_status.return_value = {
        "run": {"status": "completed", "conclusion": "success"},
        "jobs": [],
    }
    pr_cache.alerts.return_value = {"alerts": [], "skipped": None, "final": True}
    pr_cache.feedback.return_value = (
        _empty_pr_feedback() if feedback is None else feedback
    )
    pr_cache.label_events.return_value = []
    for name, error in (errors or {}).items():
        getattr(pr_cache, name).side_effect = error

    health = assess_open_pr(
        PR if pr is None else pr,
        pr_cache=pr_cache,
        trusted=frozenset(),
        handled_at=handled_at,
    )
    return health, pr_cache


class TestAssessOpenPr:
    """Full-mode assessment of an open PR, keyed by the PR alone."""

    def test_trusted_clean_pr_fills_every_verdict(self) -> None:
        """A clean PR by a trusted author: every check runs, no issue number."""
        health, pr_cache = _assess_open(_empty_pr_feedback(approvals=[_approval()]))

        assert health.issue_number is None
        assert health.branch == "1-fix"
        assert health.branch_status is None
        assert health.pr_number == 1
        assert health.pr_author == "owner"
        assert health.head_sha == "abc123"
        assert health.draft is False
        assert health.base_branch == "main"
        assert health.mergeable_state == "clean"
        assert health.ci_status == "completed"
        assert health.ci_conclusion == "success"
        assert health.author_trusted is True
        assert health.alerts == ()
        assert health.alerts_final is True
        assert health.trusted_feedback is False
        assert health.untrusted_feedback == ()
        assert health.approved is True
        assert health.lookup_error == ()
        pr_cache.mergeable_state.assert_called_once_with(PR, None)
        pr_cache.ci_status.assert_called_once_with(PR, None)
        pr_cache.alerts.assert_called_once_with(PR, None)
        pr_cache.feedback.assert_called_once_with(PR, None)
        pr_cache.find_pr.assert_not_called()
        pr_cache.label_events.assert_not_called()
        pr_cache.branch_ci_status.assert_not_called()

    def test_requested_reviewers_from_the_pr(self) -> None:
        """Pending review requests of the open-PR list become a tuple."""
        pr: OpenPullRequest = {**PR, "requested_reviewers": ["alice"]}
        health, _ = _assess_open(pr=pr)

        assert health.requested_reviewers == ("alice",)

    def test_requested_reviewers_missing_key_is_empty(self) -> None:
        """A PR without the ``requested_reviewers`` key gives an empty tuple."""
        health, _ = _assess_open()

        assert health.requested_reviewers == ()

    def test_merge_conflict_does_not_stop_the_checks(self) -> None:
        """Full mode: a dirty PR still gets CI, alerts and feedback checked."""
        health, pr_cache = _assess_open(mergeable_state="dirty")

        assert health.merge_conflict is True
        assert health.ci_status == "completed"
        assert health.trusted_feedback is False
        pr_cache.feedback.assert_called_once()

    def test_untrusted_author_skips_alerts_and_feedback(self) -> None:
        """An untrusted PR author gets merge state and CI only."""
        health, pr_cache = _assess_open(pr=_make_pr("stranger", "NONE"))

        assert health.author_trusted is False
        assert health.pr_author == "stranger"
        assert health.mergeable_state == "clean"
        assert health.ci_status == "completed"
        assert health.alerts is None
        assert health.trusted_feedback is None
        assert health.untrusted_feedback is None
        assert health.approved is None
        pr_cache.alerts.assert_not_called()
        pr_cache.feedback.assert_not_called()


class TestFeedbackWithoutIssue:
    """Without an issue: threads, standing reviews and trusted comments count."""

    def test_trusted_comment_counts_without_handled_at(self) -> None:
        """No handled watermark: every trusted conversation comment counts."""
        health, pr_cache = _assess_open(
            _empty_pr_feedback(conversation_comments=[_comment(AFTER_WATERMARK)])
        )

        assert health.trusted_comments == 1
        assert health.trusted_feedback is True
        assert health.review_watermark is None
        pr_cache.label_events.assert_not_called()

    def test_handled_at_filters_comments(self) -> None:
        """A comment older than ``handled_at`` does not count, a newer one does."""
        health, pr_cache = _assess_open(
            _empty_pr_feedback(
                conversation_comments=[
                    _comment(BEFORE_WATERMARK, comment_id=1),
                    _comment(AFTER_WATERMARK, comment_id=2),
                ]
            ),
            handled_at=HANDLED_AT,
        )

        assert health.trusted_comments == 1
        assert health.trusted_feedback is True
        assert health.review_watermark == HANDLED_AT
        pr_cache.label_events.assert_not_called()

    def test_handled_at_older_comment_only_is_clean(self) -> None:
        """Only comments older than ``handled_at``: no trusted feedback."""
        health, _ = _assess_open(
            _empty_pr_feedback(conversation_comments=[_comment(BEFORE_WATERMARK)]),
            handled_at=HANDLED_AT,
        )

        assert health.trusted_comments == 0
        assert health.trusted_feedback is False

    def test_handled_at_does_not_filter_changes_requested(self) -> None:
        """A changes-requested review older than ``handled_at`` still counts."""
        health, _ = _assess_open(
            _empty_pr_feedback(changes_requested=[_review(BEFORE_WATERMARK)]),
            handled_at=HANDLED_AT,
        )

        assert health.trusted_changes_requested == 1
        assert health.trusted_feedback is True

    @pytest.mark.parametrize("author", ["owner", "OWNER", "dependabot[bot]"])
    def test_pr_author_and_bot_comments_do_not_count(self, author: str) -> None:
        """Comments by the PR author (any case) or a ``[bot]`` login never count."""
        health, _ = _assess_open(
            _empty_pr_feedback(
                conversation_comments=[
                    _comment(AFTER_WATERMARK, author=author, association="OWNER")
                ]
            )
        )

        assert health.trusted_comments == 0
        assert health.trusted_feedback is False

    @pytest.mark.parametrize("handled_at", [None, HANDLED_AT])
    def test_untrusted_comment_is_ignored(self, handled_at: str | None) -> None:
        """An untrusted conversation comment is neither trusted nor untrusted feedback."""
        health, _ = _assess_open(
            _empty_pr_feedback(
                conversation_comments=[
                    _comment(AFTER_WATERMARK, author="stranger", association="NONE")
                ]
            ),
            handled_at=handled_at,
        )

        assert health.untrusted_feedback == ()
        assert health.trusted_comments == 0
        assert health.trusted_feedback is False

    def test_untrusted_pr_author_keeps_review_watermark(self) -> None:
        """``review_watermark`` carries ``handled_at`` even when no feedback is read."""
        health, pr_cache = _assess_open(
            pr=_make_pr("stranger", "NONE"), handled_at=HANDLED_AT
        )

        assert health.author_trusted is False
        assert health.review_watermark == HANDLED_AT
        pr_cache.feedback.assert_not_called()

    def test_trusted_unresolved_thread_counts(self) -> None:
        """A trusted unresolved thread sets ``trusted_feedback``."""
        health, pr_cache = _assess_open(
            _empty_pr_feedback(unresolved_threads=[_thread()])
        )

        assert health.trusted_feedback is True
        pr_cache.label_events.assert_not_called()

    def test_trusted_changes_requested_review_counts(self) -> None:
        """Every standing changes-requested review counts; no watermark applies."""
        health, pr_cache = _assess_open(
            _empty_pr_feedback(
                changes_requested=[_review("2020-01-01T00:00:00+00:00")],
                approvals=[_approval()],
            )
        )

        assert health.trusted_feedback is True
        assert health.approved is False
        pr_cache.label_events.assert_not_called()

    def test_counts_without_issue(self) -> None:
        """Every standing trusted review counts, and every trusted comment."""
        health, _ = _assess_open(
            _empty_pr_feedback(
                unresolved_threads=[_thread()],
                changes_requested=[
                    _review("2020-01-01T00:00:00+00:00"),
                    _review(None, author="other"),
                    _review(None, author="stranger", association="NONE"),
                ],
                conversation_comments=[_comment(None)],
            )
        )

        assert health.trusted_threads == 1
        assert health.trusted_changes_requested == 2
        assert health.trusted_comments == 1
        assert health.trusted_feedback is True
        assert health.review_watermark is None

    def test_untrusted_changes_requested_review_is_untrusted_feedback(self) -> None:
        """An untrusted changes-requested review goes to ``untrusted_feedback``."""
        review = _review(None, author="stranger", association="NONE")
        health, _ = _assess_open(_empty_pr_feedback(changes_requested=[review]))

        assert health.trusted_feedback is False
        assert health.untrusted_feedback == (review,)


class TestCheckErrors:
    """A failing check is logged with the PR as subject and named in ``lookup_error``."""

    @pytest.mark.parametrize(
        ("method", "check", "action"),
        [
            ("mergeable_state", "merge_conflict", "check merge conflict"),
            ("ci_status", "ci", "check CI status"),
            ("alerts", "alerts", "check alerts"),
            ("feedback", "review_comments", "check review comments"),
        ],
    )
    def test_check_error_names_the_pr(
        self,
        caplog: pytest.LogCaptureFixture,
        method: str,
        check: str,
        action: str,
    ) -> None:
        """The log line reads ``... for PR #1: ...``; the other checks still run."""
        caplog.set_level(logging.WARNING, logger=ASSESS)

        health, _ = _assess_open(errors={method: RuntimeError("boom")})

        assert health.lookup_error == (check,)
        assert _warning_messages(caplog) == [f"Failed to {action} for PR #1: boom"]
        assert health.author_trusted is True
