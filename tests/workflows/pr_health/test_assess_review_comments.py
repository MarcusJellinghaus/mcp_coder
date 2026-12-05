"""Tests for review-comment detection in assess.py."""

import pytest

from mcp_coder.mcp_workspace_github import EventData
from mcp_coder.workflows.pr_health.assess import _review_comments_watermark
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
    _labeled,
    _make_issue,
    _review,
    _thread,
)


class TestReviewCommentsWatermark:
    """Tests for _review_comments_watermark()."""

    def test_no_status_91_event_returns_none(self) -> None:
        """First-ever arrival: no status-91 event anywhere."""
        events: list[EventData] = [
            _labeled(CREATED_LABEL, "2024-01-01T00:00:00Z"),
        ]

        result = _review_comments_watermark(events, REVIEW_LABEL, CREATED_LABEL)

        assert result is None

    def test_single_cycle_returns_relabel_timestamp(self) -> None:
        """One status-91 event followed by one status-10 event."""
        events: list[EventData] = [
            _labeled(CREATED_LABEL, "2024-01-01T00:00:00Z"),
            _labeled(REVIEW_LABEL, "2024-01-02T00:00:00Z"),
            _labeled(CREATED_LABEL, "2024-01-03T00:00:00Z"),
        ]

        result = _review_comments_watermark(events, REVIEW_LABEL, CREATED_LABEL)

        assert result == "2024-01-03T00:00:00Z"

    def test_two_cycles_uses_last_status_91_event(self) -> None:
        """Two status-91/status-10 relabel cycles: uses the last status-91 event."""
        events: list[EventData] = [
            _labeled(CREATED_LABEL, "2024-01-01T00:00:00Z"),
            _labeled(REVIEW_LABEL, "2024-01-02T00:00:00Z"),
            _labeled(CREATED_LABEL, "2024-01-03T00:00:00Z"),
            _labeled(REVIEW_LABEL, "2024-01-04T00:00:00Z"),
            _labeled(CREATED_LABEL, "2024-01-05T00:00:00Z"),
        ]

        result = _review_comments_watermark(events, REVIEW_LABEL, CREATED_LABEL)

        assert result == "2024-01-05T00:00:00Z"

    def test_no_subsequent_status_10_returns_none(self) -> None:
        """status-91 event with no subsequent status-10 event in the list."""
        events: list[EventData] = [
            _labeled(CREATED_LABEL, "2024-01-01T00:00:00Z"),
            _labeled(REVIEW_LABEL, "2024-01-02T00:00:00Z"),
        ]

        result = _review_comments_watermark(events, REVIEW_LABEL, CREATED_LABEL)

        assert result is None

    def test_empty_events_returns_none(self) -> None:
        """Empty events list returns None."""
        events: list[EventData] = []

        result = _review_comments_watermark(events, REVIEW_LABEL, CREATED_LABEL)

        assert result is None


class TestCheckReviewComments:
    """Tests for the review-comments check of assess_pr()."""

    def test_unresolved_thread_escalates(self) -> None:
        """An unresolved review thread counts even with a watermark present."""
        issue = _make_issue(1)

        health, pr_cache = _assess(
            _empty_pr_feedback(
                unresolved_threads=[_thread()],
                conversation_comments=[_comment(BEFORE_WATERMARK)],
            ),
            events=WATERMARK_EVENTS,
            issue=issue,
        )

        assert health.trusted_feedback is True
        pr_cache.feedback.assert_called_once_with(PR, issue)
        pr_cache.label_events.assert_not_called()

    @pytest.mark.parametrize(
        ("submitted_at", "events", "expected"),
        [
            pytest.param(BEFORE_WATERMARK, WATERMARK_EVENTS, False, id="before"),
            pytest.param(AFTER_WATERMARK, WATERMARK_EVENTS, True, id="after"),
            pytest.param(BEFORE_WATERMARK, [], True, id="no-watermark"),
            pytest.param(None, WATERMARK_EVENTS, True, id="none-submitted-at"),
        ],
    )
    def test_changes_requested_watermark(
        self,
        submitted_at: str | None,
        events: list[EventData],
        expected: bool,
    ) -> None:
        """A CHANGES_REQUESTED review counts only if newer than the watermark."""
        issue = _make_issue(2)

        health, pr_cache = _assess(
            _empty_pr_feedback(changes_requested=[_review(submitted_at)]),
            events=events,
            issue=issue,
        )

        assert health.trusted_feedback is expected
        pr_cache.label_events.assert_called_once_with(PR, issue)

    def test_no_feedback_does_not_escalate(self) -> None:
        """No threads, reviews or comments: no feedback, no events fetch."""
        health, pr_cache = _assess(_empty_pr_feedback(), issue=_make_issue(8))

        assert health.trusted_feedback is False
        assert health.untrusted_feedback == ()
        pr_cache.label_events.assert_not_called()

    def test_marked_comment_only_does_not_escalate(self) -> None:
        """An automated ❌ note alone never counts, and skips the events fetch."""
        health, pr_cache = _assess(
            _empty_pr_feedback(
                conversation_comments=[
                    _comment(AFTER_WATERMARK, "## ❌ Implementation Failed\ndetails")
                ]
            ),
            events=WATERMARK_EVENTS,
            issue=_make_issue(9),
        )

        assert health.trusted_feedback is False
        pr_cache.label_events.assert_not_called()

    def test_marker_on_later_line_escalates(self) -> None:
        """A ❌ outside the first line does not mark the comment as automated."""
        health, _ = _assess(
            _empty_pr_feedback(
                conversation_comments=[
                    _comment(AFTER_WATERMARK, "Please check\n❌ this fails")
                ]
            ),
            events=WATERMARK_EVENTS,
            issue=_make_issue(12),
        )

        assert health.trusted_feedback is True

    def test_marked_and_human_comment_escalates(self) -> None:
        """A new human comment counts even alongside a ❌ note."""
        health, _ = _assess(
            _empty_pr_feedback(
                conversation_comments=[
                    _comment(AFTER_WATERMARK, "## ❌ Implementation Failed", 1),
                    _comment(AFTER_WATERMARK, "please rename this", 2),
                ]
            ),
            events=WATERMARK_EVENTS,
            issue=_make_issue(13),
        )

        assert health.trusted_feedback is True

    def test_only_alerts_does_not_escalate(self) -> None:
        """Code-scanning alerts in the feedback never count as review feedback."""
        health, _ = _assess(
            _empty_pr_feedback(alerts=[{"message": "sql injection"}]),
            issue=_make_issue(3),
        )

        assert health.trusted_feedback is False

    def test_first_ever_comment_escalates(self) -> None:
        """A conversation comment with no prior status-91 event counts."""
        health, _ = _assess(
            _empty_pr_feedback(conversation_comments=[_comment(BEFORE_WATERMARK)]),
            issue=_make_issue(4),
        )

        assert health.trusted_feedback is True

    def test_comment_before_watermark_does_not_escalate(self) -> None:
        """A comment older than the watermark does not count."""
        health, _ = _assess(
            _empty_pr_feedback(conversation_comments=[_comment(BEFORE_WATERMARK)]),
            events=WATERMARK_EVENTS,
            issue=_make_issue(5),
        )

        assert health.trusted_feedback is False

    def test_comment_after_watermark_escalates(self) -> None:
        """A comment newer than the watermark counts."""
        health, _ = _assess(
            _empty_pr_feedback(conversation_comments=[_comment(AFTER_WATERMARK)]),
            events=WATERMARK_EVENTS,
            issue=_make_issue(6),
        )

        assert health.trusted_feedback is True

    def test_comment_with_none_created_at_escalates(self) -> None:
        """A comment with a missing created_at counts without raising."""
        health, _ = _assess(
            _empty_pr_feedback(conversation_comments=[_comment(None)]),
            events=WATERMARK_EVENTS,
            issue=_make_issue(7),
        )

        assert health.trusted_feedback is True

    def test_feedback_exception_swallowed(self) -> None:
        """A feedback exception is swallowed and leaves the fields unchecked."""
        health, _ = _assess(
            issue=_make_issue(10), errors={"feedback": RuntimeError("boom")}
        )

        assert health.trusted_feedback is None
        assert health.untrusted_feedback is None

    def test_label_events_exception_swallowed(self) -> None:
        """A label_events exception is swallowed and leaves the fields unchecked."""
        health, _ = _assess(
            _empty_pr_feedback(conversation_comments=[_comment(BEFORE_WATERMARK)]),
            issue=_make_issue(11),
            errors={"label_events": RuntimeError("boom")},
        )

        assert health.trusted_feedback is None
        assert health.untrusted_feedback is None
