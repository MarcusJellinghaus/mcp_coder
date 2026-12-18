"""Tests for "Comment" reviews (``commented_reviews``) in the review-comments check."""

import logging
from typing import Any

import pytest

from mcp_coder.workflows.pr_health.assess import escalation_target
from tests.workflows.pr_health._review_comments_helpers import (
    AFTER_WATERMARK,
    BEFORE_WATERMARK,
    WATERMARK_EVENTS,
    _assess,
    _empty_pr_feedback,
    _review,
    _warning_messages,
)
from tests.workflows.pr_health.test_assess_open_pr import HANDLED_AT, _assess_open
from tests.workflows.pr_health.test_checks import (
    CHECKS,
    _make_pr_issue,
    _run,
    _setup,
)

COPILOT = "copilot-pull-request-reviewer[bot]"


def _approval(author: str = "reviewer") -> dict[str, Any]:
    return {
        "author": author,
        "author_association": "MEMBER",
        "submitted_at": "2024-08-01T00:00:00+00:00",
    }


class TestIssueRow:
    """On an issue row "Comment" reviews are filtered by the 91 → 10 watermark."""

    def test_newer_trusted_review_counts(self) -> None:
        """A trusted "Comment" review newer than the watermark is trusted feedback."""
        health, _ = _assess(
            _empty_pr_feedback(commented_reviews=[_review(AFTER_WATERMARK)]),
            events=WATERMARK_EVENTS,
        )

        assert health.trusted_comment_reviews == 1
        assert health.trusted_feedback is True

    def test_older_trusted_review_does_not_count(self) -> None:
        """A "Comment" review older than the watermark does not count."""
        health, _ = _assess(
            _empty_pr_feedback(commented_reviews=[_review(BEFORE_WATERMARK)]),
            events=WATERMARK_EVENTS,
        )

        assert health.trusted_comment_reviews == 0
        assert health.trusted_feedback is False

    def test_only_comment_review_reads_label_events(self) -> None:
        """A "Comment" review alone is enough to read the label history."""
        _, pr_cache = _assess(
            _empty_pr_feedback(commented_reviews=[_review(AFTER_WATERMARK)]),
            events=WATERMARK_EVENTS,
        )

        pr_cache.label_events.assert_called_once()

    def test_marked_body_does_not_count(self) -> None:
        """A review whose first line carries ❌ is an automated note, not feedback."""
        health, _ = _assess(
            _empty_pr_feedback(
                commented_reviews=[_review(AFTER_WATERMARK, "❌ CI failed")]
            ),
        )

        assert health.trusted_comment_reviews == 0
        assert health.trusted_feedback is False

    def test_escalates_to_review_comments(self) -> None:
        """A status-10 issue whose only feedback is a "Comment" review escalates."""
        health, _ = _assess(
            _empty_pr_feedback(commented_reviews=[_review(AFTER_WATERMARK)]),
        )

        assert escalation_target(health) == "pr_review_comments"

    def test_review_then_approval_by_same_reviewer_still_counts(self) -> None:
        """A later approval by the same reviewer does not cancel the review."""
        health, _ = _assess(
            _empty_pr_feedback(
                commented_reviews=[_review(AFTER_WATERMARK)],
                approvals=[_approval()],
            ),
            first_hit_only=False,
        )

        assert health.trusted_comment_reviews == 1
        assert health.trusted_feedback is True
        assert health.approved is True


class TestPrRow:
    """Without an issue "Comment" reviews are filtered by the handled watermark."""

    def test_newer_than_handled_counts(self) -> None:
        """A trusted "Comment" review newer than ``handled_at`` counts."""
        health, pr_cache = _assess_open(
            _empty_pr_feedback(commented_reviews=[_review(AFTER_WATERMARK)]),
            handled_at=HANDLED_AT,
        )

        assert health.trusted_comment_reviews == 1
        assert health.trusted_feedback is True
        pr_cache.label_events.assert_not_called()

    def test_older_than_handled_does_not_count(self) -> None:
        """A "Comment" review older than ``handled_at`` does not count."""
        health, _ = _assess_open(
            _empty_pr_feedback(commented_reviews=[_review(BEFORE_WATERMARK)]),
            handled_at=HANDLED_AT,
        )

        assert health.trusted_comment_reviews == 0
        assert health.trusted_feedback is False

    def test_pr_authors_own_review_does_not_count(self) -> None:
        """The PR author's own "Comment" review never counts on a PR row."""
        health, _ = _assess_open(
            _empty_pr_feedback(
                commented_reviews=[
                    _review(AFTER_WATERMARK, author="owner", association="OWNER")
                ]
            ),
        )

        assert health.trusted_comment_reviews == 0
        assert health.trusted_feedback is False


class TestNotCounted:
    """Bot and untrusted "Comment" reviews are neither trusted nor untrusted feedback."""

    @pytest.mark.parametrize(
        ("author", "association"),
        [(COPILOT, "NONE"), (COPILOT, "OWNER"), ("stranger", "NONE")],
    )
    def test_issue_row(self, author: str, association: str) -> None:
        """Issue row: not counted, not in ``untrusted_feedback``."""
        health, _ = _assess(
            _empty_pr_feedback(
                commented_reviews=[
                    _review(AFTER_WATERMARK, author=author, association=association)
                ]
            ),
        )

        assert health.trusted_comment_reviews == 0
        assert health.trusted_feedback is False
        assert health.untrusted_feedback == ()

    @pytest.mark.parametrize(
        ("author", "association"),
        [(COPILOT, "NONE"), (COPILOT, "OWNER"), ("stranger", "NONE")],
    )
    def test_pr_row(self, author: str, association: str) -> None:
        """PR row: not counted, not in ``untrusted_feedback``."""
        health, _ = _assess_open(
            _empty_pr_feedback(
                commented_reviews=[
                    _review(AFTER_WATERMARK, author=author, association=association)
                ]
            ),
        )

        assert health.trusted_comment_reviews == 0
        assert health.trusted_feedback is False
        assert health.untrusted_feedback == ()

    def test_untrusted_review_logs_no_warning(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """An untrusted "Comment" review logs no untrusted-feedback line."""
        issue_manager, _, pr_cache = _setup(monkeypatch)
        pr_cache.feedback.return_value = _empty_pr_feedback(
            commented_reviews=[
                _review(AFTER_WATERMARK, author="stranger", association="NONE")
            ]
        )

        with caplog.at_level(logging.WARNING, logger=CHECKS):
            _run(_make_pr_issue(20))

        assert not _warning_messages(caplog)
        issue_manager.transition_issue_label.assert_not_called()
