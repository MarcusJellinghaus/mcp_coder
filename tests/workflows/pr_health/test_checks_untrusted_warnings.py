"""Tests for the untrusted-input WARNING lines of check_pr_health()."""

import logging

import pytest

from mcp_coder.mcp_workspace_github import OpenPullRequest
from tests.workflows.pr_health._review_comments_helpers import (
    AFTER_WATERMARK,
    BEFORE_WATERMARK,
    MOCK_REVIEW_LABELS_CONFIG,
    WATERMARK_EVENTS,
    _comment,
    _empty_pr_feedback,
    _thread,
    _warning_messages,
)
from tests.workflows.pr_health.test_checks import (
    CHECKS,
    _make_pr,
    _make_pr_issue,
    _run,
    _setup,
)

UNTRUSTED_FEEDBACK = (
    "PR-health: test-repo #20: untrusted PR feedback from @stranger — review manually"
)
UNTRUSTED_AUTHOR = (
    "PR-health: test-repo #20: untrusted PR author @stranger"
    " — review comments and alerts not checked"
)


def _untrusted_pr() -> OpenPullRequest:
    return {**_make_pr(), "user": "stranger", "author_association": "NONE"}


def _untrusted_messages(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [m for m in _warning_messages(caplog) if "untrusted" in m]


class TestUntrustedFeedbackWarning:
    """The untrusted-feedback line is logged only when nothing escalates."""

    def test_untrusted_thread_only(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """An untrusted thread alone logs one line and changes no label."""
        issue_manager, _, _, pr_cache = _setup(monkeypatch)
        pr_cache.feedback.return_value = _empty_pr_feedback(
            unresolved_threads=[_thread("stranger", "NONE")]
        )

        with caplog.at_level(logging.WARNING, logger=CHECKS):
            _run(_make_pr_issue(20))

        assert _warning_messages(caplog) == [UNTRUSTED_FEEDBACK]
        issue_manager.transition_issue_label.assert_not_called()

    def test_same_login_on_thread_and_comment_listed_once(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A login on both a thread and a new comment is listed once."""
        _, _, _, pr_cache = _setup(monkeypatch)
        pr_cache.feedback.return_value = _empty_pr_feedback(
            unresolved_threads=[_thread("stranger", "NONE")],
            conversation_comments=[
                _comment(AFTER_WATERMARK, author="stranger", association="NONE")
            ],
        )

        with caplog.at_level(logging.WARNING, logger=CHECKS):
            _run(_make_pr_issue(20))

        assert _warning_messages(caplog) == [UNTRUSTED_FEEDBACK]

    def test_old_untrusted_items_log_nothing(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Untrusted reviews/comments older than the watermark log no line."""
        _, _, _, pr_cache = _setup(monkeypatch)
        pr_cache.feedback.return_value = _empty_pr_feedback(
            conversation_comments=[
                _comment(BEFORE_WATERMARK, author="b", association="NONE")
            ],
        )
        pr_cache.label_events.return_value = WATERMARK_EVENTS

        with caplog.at_level(logging.WARNING, logger=CHECKS):
            _run(_make_pr_issue(20))

        assert not _warning_messages(caplog)

    def test_untrusted_thread_listed_despite_old_items(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """An untrusted thread is reported even when other items are old."""
        _, _, _, pr_cache = _setup(monkeypatch)
        pr_cache.feedback.return_value = _empty_pr_feedback(
            unresolved_threads=[_thread("stranger", "NONE")],
            conversation_comments=[
                _comment(BEFORE_WATERMARK, author="old", association="NONE")
            ],
        )
        pr_cache.label_events.return_value = WATERMARK_EVENTS

        with caplog.at_level(logging.WARNING, logger=CHECKS):
            _run(_make_pr_issue(20))

        assert _warning_messages(caplog) == [UNTRUSTED_FEEDBACK]

    def test_mixed_trusted_and_untrusted_escalates_without_line(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A trusted item escalates; no untrusted-feedback line is logged."""
        issue_manager, _, _, pr_cache = _setup(monkeypatch)
        monkeypatch.setattr(
            "mcp_coder.workflow_utils.label_transitions.load_labels_config",
            lambda *a, **k: MOCK_REVIEW_LABELS_CONFIG,
        )
        pr_cache.feedback.return_value = _empty_pr_feedback(
            unresolved_threads=[_thread("stranger", "NONE")],
            conversation_comments=[_comment(AFTER_WATERMARK)],
        )

        with caplog.at_level(logging.WARNING, logger=CHECKS):
            _run(_make_pr_issue(20))

        issue_manager.transition_issue_label.assert_called_once()
        assert not _untrusted_messages(caplog)


class TestUntrustedAuthorWarning:
    """The untrusted-author line is logged only when nothing escalates."""

    def test_untrusted_pr_author_line(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """An untrusted PR author logs one line; feedback is not fetched."""
        issue_manager, _, _, pr_cache = _setup(monkeypatch)
        pr_cache.find_pr.return_value = _untrusted_pr()

        with caplog.at_level(logging.WARNING, logger=CHECKS):
            _run(_make_pr_issue(20))

        assert _warning_messages(caplog) == [UNTRUSTED_AUTHOR]
        pr_cache.feedback.assert_not_called()
        issue_manager.transition_issue_label.assert_not_called()

    def test_dirty_pr_with_untrusted_author_logs_no_untrusted_line(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A merge-conflict escalation wins; the author line is not logged."""
        issue_manager, _, _, pr_cache = _setup(monkeypatch)
        pr_cache.find_pr.return_value = _untrusted_pr()
        pr_cache.mergeable_state.return_value = "dirty"

        with caplog.at_level(logging.WARNING, logger=CHECKS):
            _run(_make_pr_issue(20))

        issue_manager.transition_issue_label.assert_called_once()
        assert not _untrusted_messages(caplog)

    def test_dirty_pr_with_untrusted_thread_logs_no_untrusted_line(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A merge-conflict escalation wins; feedback is never fetched."""
        issue_manager, _, _, pr_cache = _setup(monkeypatch)
        pr_cache.mergeable_state.return_value = "dirty"
        pr_cache.feedback.return_value = _empty_pr_feedback(
            unresolved_threads=[_thread("stranger", "NONE")]
        )

        with caplog.at_level(logging.WARNING, logger=CHECKS):
            _run(_make_pr_issue(20))

        issue_manager.transition_issue_label.assert_called_once()
        pr_cache.feedback.assert_not_called()
        assert not _untrusted_messages(caplog)
