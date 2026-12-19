"""Tests for the comment helpers of the analyse-issue workflow."""

from dataclasses import replace

import pytest

from mcp_coder.mcp_workspace_github import CommentData
from mcp_coder.workflow_utils.failure_handling import build_failure_comment
from mcp_coder.workflows.analyse_issue.comments import (
    RERUN_MARKER,
    SUMMARY_MARKER_PREFIX,
    RunSummary,
    find_last_read,
    is_bot_comment,
    last_read,
    new_answers,
    rerun_comment,
    summary_comment,
    summary_marker,
)

BOT = "mcp-bot"
TRUSTED: frozenset[str] = frozenset({"alice"})


def _comment(
    comment_id: int,
    body: str,
    user: str | None = "alice",
    association: str | None = "NONE",
) -> CommentData:
    return CommentData(
        id=comment_id,
        body=body,
        user=user,
        created_at=None,
        updated_at=None,
        url=f"https://github.com/o/r/issues/1#issuecomment-{comment_id}",
        author_association=association,
    )


EMPTY_SUMMARY = RunSummary(
    answer_urls=[],
    comments_read=0,
    last_read_id=None,
    open_questions=0,
    questions_left_out=0,
    unreadable_links=[],
    unlisted_links=[],
    blockers_unreadable=False,
    checkout_changed=False,
    other_base_branch=None,
)


class TestSummaryMarker:
    """Marker text and its round trip through find_last_read."""

    @pytest.mark.parametrize("last_id", [12345, None])
    def test_round_trip(self, last_id: int | None) -> None:
        marker = summary_marker(last_id)
        assert marker.startswith(SUMMARY_MARKER_PREFIX)
        comments = [_comment(1, f"text\n{marker}", user=BOT)]
        assert find_last_read(comments, BOT) == (True, last_id)

    def test_none_is_spelled_none(self) -> None:
        assert summary_marker(None) == f"{SUMMARY_MARKER_PREFIX}none -->"


class TestFindLastRead:
    """Only summary markers in comments by the token user count."""

    def test_no_comments(self) -> None:
        assert find_last_read([], BOT) == (False, None)

    def test_marker_by_other_user_ignored(self) -> None:
        comments = [_comment(1, summary_marker(99), user="mallory")]
        assert find_last_read(comments, BOT) == (False, None)

    def test_token_user_case_insensitive(self) -> None:
        comments = [_comment(1, summary_marker(7), user="MCP-Bot")]
        assert find_last_read(comments, BOT) == (True, 7)

    def test_newest_marker_wins(self) -> None:
        comments = [
            _comment(1, summary_marker(5), user=BOT),
            _comment(2, "answer"),
            _comment(3, summary_marker(10), user=BOT),
            _comment(4, summary_marker(99), user="mallory"),
        ]
        assert find_last_read(comments, BOT) == (True, 10)

    def test_rerun_comment_is_not_a_summary(self) -> None:
        comments = [
            _comment(1, summary_marker(5), user=BOT),
            _comment(2, rerun_comment(1), user=BOT),
        ]
        assert find_last_read(comments, BOT) == (True, 5)

    def test_only_rerun_comment(self) -> None:
        comments = [_comment(2, rerun_comment(1), user=BOT)]
        assert find_last_read(comments, BOT) == (False, None)

    def test_user_none_ignored(self) -> None:
        comments = [_comment(1, summary_marker(5), user=None)]
        assert find_last_read(comments, BOT) == (False, None)


class TestIsBotComment:
    """Recognises the bot's own comments."""

    def test_summary(self) -> None:
        assert is_bot_comment(summary_comment(EMPTY_SUMMARY))

    def test_rerun(self) -> None:
        assert is_bot_comment(rerun_comment(3))

    def test_failure_comment(self) -> None:
        body = build_failure_comment(
            "https://github.com/o/r",
            title="Issue analysis",
            kind="Failed",
            fields=[("Error", "boom")],
        )
        assert is_bot_comment(body)

    def test_normal_answer(self) -> None:
        assert not is_bot_comment("1. Yes, run it daily.\n2. No comment needed.")


class TestNewAnswers:
    """Selection of new trusted answers."""

    def test_filters(self) -> None:
        comments = [
            _comment(1, "old answer"),
            _comment(2, "new answer"),
            _comment(3, "stranger", user="mallory"),
            _comment(4, "member", user="bob", association="MEMBER"),
            _comment(5, summary_marker(4), user="alice"),
            _comment(6, rerun_comment(1), user="alice"),
        ]
        result = new_answers(comments, 1, TRUSTED)
        assert [c["id"] for c in result] == [2, 4]

    def test_none_keeps_all_trusted(self) -> None:
        comments = [
            _comment(1, "first"),
            _comment(2, "stranger", user="mallory"),
            _comment(3, "second"),
        ]
        result = new_answers(comments, None, TRUSTED)
        assert [c["id"] for c in result] == [1, 3]

    @pytest.mark.parametrize("body", ["/analyse", " /approve\n", "  /analyse_auto \n"])
    def test_drops_github_command(self, body: str) -> None:
        comments = [_comment(1, body), _comment(2, "answer")]
        assert [c["id"] for c in new_answers(comments, None, TRUSTED)] == [2]

    @pytest.mark.parametrize(
        "body", ["/analyse please", "/analysed", "/analyse_auto please"]
    )
    def test_keeps_text_beyond_command(self, body: str) -> None:
        comments = [_comment(1, body)]
        assert [c["id"] for c in new_answers(comments, None, TRUSTED)] == [1]

    def test_keeps_api_order(self) -> None:
        comments = [_comment(9, "b"), _comment(8, "a")]
        assert [c["id"] for c in new_answers(comments, None, TRUSTED)] == [9, 8]


class TestLastRead:
    """Highest comment id."""

    def test_empty(self) -> None:
        assert last_read([]) is None

    def test_max(self) -> None:
        assert last_read([_comment(5, "a"), _comment(9, "b"), _comment(7, "c")]) == 9


class TestSummaryComment:
    """Fixed-text summary comment."""

    def test_minimal(self) -> None:
        text = summary_comment(EMPTY_SUMMARY)
        lines = text.splitlines()
        assert lines[0] == "## 🤖 Issue analysis"
        assert lines[-1] == summary_marker(None)
        assert "Answers used" not in text
        assert "left out" not in text
        assert "could not be read" not in text
        assert "limit" not in text
        assert "checkout changed" not in text
        assert "base branch" not in text

    def test_full(self) -> None:
        summary = replace(
            EMPTY_SUMMARY,
            answer_urls=["https://github.com/o/r/issues/1#issuecomment-2"],
            comments_read=4,
            last_read_id=42,
            open_questions=3,
            questions_left_out=2,
            unreadable_links=[7, 8],
            unlisted_links=[11],
            blockers_unreadable=True,
            checkout_changed=True,
            other_base_branch="feature/x",
        )
        text = summary_comment(summary)
        assert text.splitlines()[-1] == summary_marker(42)
        assert "Comments read: 4" in text
        assert "https://github.com/o/r/issues/1#issuecomment-2" in text
        assert "Open questions left: 3" in text
        assert "2 more points were left out." in text
        assert "Linked issues that could not be read: #7, #8" in text
        assert "Linked issues not read (limit): #11" in text
        assert "The list of blockers could not be read." in text
        assert (
            "The checkout changed during the analysis or could not be checked." in text
        )
        assert (
            "The issue sets base branch `feature/x`; "
            "the analysis read the current checkout." in text
        )

    def test_never_contains_comment_body(self) -> None:
        secret = "SECRET ANSWER TEXT"
        answer = _comment(2, secret)
        summary = replace(
            EMPTY_SUMMARY,
            answer_urls=[answer["url"]],
            comments_read=1,
            last_read_id=answer["id"],
        )
        assert secret not in summary_comment(summary)

    def test_approval_line_before_marker(self) -> None:
        line = "Approved: status-02:awaiting-planning."
        summary = replace(EMPTY_SUMMARY, last_read_id=5, approval_line=line)
        lines = summary_comment(summary).splitlines()
        assert lines[-3:] == [line, "", summary_marker(5)]

    def test_no_approval_line_leaves_comment_unchanged(self) -> None:
        assert summary_comment(replace(EMPTY_SUMMARY, approval_line=None)) == (
            "## 🤖 Issue analysis\n\nComments read: 0.\nOpen questions left: 0.\n\n"
            f"{summary_marker(None)}"
        )


class TestRerunComment:
    """Fixed-text "please run again" comment."""

    def test_text(self) -> None:
        text = rerun_comment(1933)
        assert RERUN_MARKER in text
        assert SUMMARY_MARKER_PREFIX not in text
        assert "`mcp-coder analyse-issue 1933`" in text
        assert "`/analyse`" in text
        assert "Nothing was written." in text
        assert text.endswith(RERUN_MARKER)
