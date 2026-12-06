"""Tests for the trusted-author gate of the review-comments check in assess_pr()."""

import pytest

from tests.workflows.pr_health._review_comments_helpers import (
    AFTER_WATERMARK,
    BEFORE_WATERMARK,
    WATERMARK_EVENTS,
    _assess,
    _comment,
    _empty_pr_feedback,
    _make_pr,
    _review,
    _thread,
)


class TestCheckReviewCommentsTrust:
    """Trust gating of review feedback in assess_pr()."""

    def test_untrusted_thread_only(self) -> None:
        """An untrusted thread alone is untrusted feedback; no events fetch."""
        health, pr_cache = _assess(
            _empty_pr_feedback(unresolved_threads=[_thread("stranger", "NONE")])
        )

        assert health.author_trusted is True
        assert health.trusted_feedback is False
        assert health.untrusted_logins == ("stranger",)
        pr_cache.label_events.assert_not_called()

    def test_untrusted_review_only(self) -> None:
        """A new untrusted changes-requested review is untrusted feedback."""
        health, pr_cache = _assess(
            _empty_pr_feedback(
                changes_requested=[
                    _review(AFTER_WATERMARK, author="stranger", association="NONE")
                ]
            )
        )

        assert health.author_trusted is True
        assert health.trusted_feedback is False
        assert health.untrusted_logins == ("stranger",)
        pr_cache.label_events.assert_called_once()

    def test_untrusted_comment_only(self) -> None:
        """A new untrusted conversation comment is untrusted feedback."""
        health, pr_cache = _assess(
            _empty_pr_feedback(
                conversation_comments=[
                    _comment(AFTER_WATERMARK, author="stranger", association="NONE")
                ]
            )
        )

        assert health.author_trusted is True
        assert health.trusted_feedback is False
        assert health.untrusted_logins == ("stranger",)
        pr_cache.label_events.assert_called_once()

    @pytest.mark.parametrize(
        ("author", "association", "trusted"),
        [
            pytest.param("boss", "OWNER", frozenset(), id="owner"),
            pytest.param("helper", "COLLABORATOR", frozenset(), id="collaborator"),
            pytest.param("Friend", "NONE", frozenset({"friend"}), id="allowlisted"),
        ],
    )
    def test_trusted_comment_escalates(
        self,
        author: str,
        association: str,
        trusted: frozenset[str],
    ) -> None:
        """A new comment by a trusted author is trusted feedback."""
        health, pr_cache = _assess(
            _empty_pr_feedback(
                conversation_comments=[
                    _comment(AFTER_WATERMARK, author=author, association=association)
                ]
            ),
            trusted=trusted,
        )

        assert health.author_trusted is True
        assert health.trusted_feedback is True
        assert health.untrusted_logins == ()
        pr_cache.feedback.assert_called_once()

    def test_mixed_trusted_and_untrusted_escalates(self) -> None:
        """A trusted item makes trusted feedback; the untrusted one is still listed."""
        health, pr_cache = _assess(
            _empty_pr_feedback(
                unresolved_threads=[_thread("stranger", "NONE")],
                conversation_comments=[_comment(AFTER_WATERMARK)],
            )
        )

        assert health.author_trusted is True
        assert health.trusted_feedback is True
        assert health.untrusted_logins == ("stranger",)
        pr_cache.label_events.assert_called_once()

    def test_missing_association_is_untrusted(self) -> None:
        """A missing association with a non-allowlisted login is untrusted."""
        health, pr_cache = _assess(
            _empty_pr_feedback(
                conversation_comments=[
                    _comment(AFTER_WATERMARK, author="ghosty", association=None)
                ]
            ),
            trusted=frozenset({"friend"}),
        )

        assert health.author_trusted is True
        assert health.trusted_feedback is False
        assert health.untrusted_logins == ("ghosty",)
        pr_cache.feedback.assert_called_once()

    def test_untrusted_pr_author_skips_feedback(self) -> None:
        """An untrusted PR author: neither alerts nor feedback are fetched."""
        health, pr_cache = _assess(
            _empty_pr_feedback(conversation_comments=[_comment(AFTER_WATERMARK)]),
            pr=_make_pr("stranger", "NONE"),
        )

        assert health.author_trusted is False
        assert health.pr_author == "stranger"
        assert health.trusted_feedback is None
        assert health.untrusted_logins is None
        pr_cache.alerts.assert_not_called()
        pr_cache.feedback.assert_not_called()

    def test_events_fetched_at_most_once(self) -> None:
        """Several reviews and comments share one label_events call."""
        health, pr_cache = _assess(
            _empty_pr_feedback(
                changes_requested=[
                    _review(BEFORE_WATERMARK, author="a", association="NONE"),
                    _review(BEFORE_WATERMARK),
                ],
                conversation_comments=[
                    _comment(BEFORE_WATERMARK, comment_id=1),
                    _comment(BEFORE_WATERMARK, comment_id=2, association="NONE"),
                ],
            ),
            events=WATERMARK_EVENTS,
        )

        assert health.author_trusted is True
        assert health.trusted_feedback is False
        assert health.untrusted_logins == ()
        pr_cache.label_events.assert_called_once()

    def test_old_untrusted_items_log_nothing(self) -> None:
        """Untrusted reviews/comments older than the watermark are not listed."""
        health, pr_cache = _assess(
            _empty_pr_feedback(
                changes_requested=[
                    _review(BEFORE_WATERMARK, author="a", association="NONE")
                ],
                conversation_comments=[
                    _comment(BEFORE_WATERMARK, author="b", association="NONE")
                ],
            ),
            events=WATERMARK_EVENTS,
        )

        assert health.author_trusted is True
        assert health.trusted_feedback is False
        assert health.untrusted_logins == ()
        pr_cache.label_events.assert_called_once()

    def test_untrusted_thread_listed_despite_old_items(self) -> None:
        """An untrusted thread is listed even when other items are old."""
        health, pr_cache = _assess(
            _empty_pr_feedback(
                unresolved_threads=[_thread("stranger", "NONE")],
                conversation_comments=[
                    _comment(BEFORE_WATERMARK, author="old", association="NONE")
                ],
            ),
            events=WATERMARK_EVENTS,
        )

        assert health.author_trusted is True
        assert health.trusted_feedback is False
        assert health.untrusted_logins == ("stranger",)
        pr_cache.label_events.assert_called_once()

    def test_same_untrusted_login_listed_once(self) -> None:
        """A login on both a thread and a comment is listed once."""
        health, pr_cache = _assess(
            _empty_pr_feedback(
                unresolved_threads=[_thread("stranger", "NONE")],
                conversation_comments=[
                    _comment(AFTER_WATERMARK, author="stranger", association="NONE")
                ],
            )
        )

        assert health.author_trusted is True
        assert health.trusted_feedback is False
        assert health.untrusted_logins == ("stranger",)
        assert health.untrusted_feedback is not None
        assert len(health.untrusted_feedback) == 2
        pr_cache.label_events.assert_called_once()
