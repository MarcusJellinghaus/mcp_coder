"""Shared constants and builders for the review-comment check tests."""

import logging
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.mcp_workspace_github import (
    BranchLookup,
    ChangesRequestedData,
    ConversationCommentData,
    EventData,
    IssueData,
    OpenPullRequest,
    ReviewThreadData,
)
from mcp_coder.workflows.pr_health.assess import PrHealth, assess_pr
from tests.github_factories import make_issue_data

CHECKS = "mcp_coder.workflows.pr_health.checks"
ASSESS = "mcp_coder.workflows.pr_health.assess"
REVIEW_LABEL = "status-91:pr-review-comments"
CREATED_LABEL = "status-10:pr-created"

BEFORE_WATERMARK = "2024-01-15T00:00:00+00:00"
AFTER_WATERMARK = "2024-07-01T00:00:00+00:00"


def _make_pr(user: str | None = "owner", association: str = "OWNER") -> OpenPullRequest:
    return {
        "number": 1,
        "head_branch": "1-fix",
        "head_sha": "abc123",
        "head_label": "owner:1-fix",
        "base_branch": "main",
        "updated_at": None,
        "user": user,
        "author_association": association,
        "draft": False,
    }


PR = _make_pr()


def _labeled(label: str, created_at: str) -> EventData:
    return {
        "event": "labeled",
        "label": label,
        "created_at": created_at,
        "actor": "someone",
    }


def _thread(
    author: str = "reviewer", association: str | None = "MEMBER"
) -> ReviewThreadData:
    return {
        "path": "src/x.py",
        "line": 1,
        "author": author,
        "body": "fix this",
        "diff_hunk": "@@ -1 +1 @@",
        "comment_id": 1,
        "thread_id": "T_1",
        "author_association": association,
    }


def _review(
    submitted_at: str | None,
    body: str = "please fix",
    *,
    author: str = "reviewer",
    association: str | None = "MEMBER",
) -> ChangesRequestedData:
    return {
        "author": author,
        "body": body,
        "submitted_at": submitted_at,
        "author_association": association,
    }


def _comment(
    created_at: str | None,
    body: str = "y",
    comment_id: int = 1,
    *,
    author: str = "reviewer",
    association: str | None = "MEMBER",
) -> ConversationCommentData:
    return {
        "author": author,
        "body": body,
        "id": comment_id,
        "created_at": created_at,
        "author_association": association,
    }


def _warning_messages(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]


# Watermark = 2024-06-01 (status-10 relabel after the last status-91).
WATERMARK_EVENTS: list[EventData] = [
    _labeled(CREATED_LABEL, "2024-01-01T00:00:00+00:00"),
    _labeled(REVIEW_LABEL, "2024-03-01T00:00:00+00:00"),
    _labeled(CREATED_LABEL, "2024-06-01T00:00:00+00:00"),
]


def _empty_pr_feedback(**overrides: Any) -> dict[str, Any]:
    feedback: dict[str, Any] = {
        "unresolved_threads": [],
        "resolved_thread_count": 0,
        "commented_reviews": [],
        "changes_requested": [],
        "commented_reviews": [],
        "conversation_comments": [],
        "alerts": [],
        "unavailable": {},
    }
    feedback.update(overrides)
    return feedback


def _make_issue(number: int) -> IssueData:
    return make_issue_data(
        number=number,
        title="PR Created Issue",
        labels=["status-10:pr-created"],
        assignees=["testuser"],
    )


MOCK_REVIEW_LABELS_CONFIG: dict[str, Any] = {
    "workflow_labels": [
        {
            "internal_id": "pr_created",
            "name": "status-10:pr-created",
            "color": "8b5cf6",
            "description": "Pull request created, awaiting approval/merge",
            "category": "human_action",
        },
        {
            "internal_id": "pr_review_comments",
            "name": "status-91:pr-review-comments",
            "color": "b60205",
            "description": (
                "PR has new review comments, unresolved threads, or a "
                "changes-requested review"
            ),
            "category": "human_action",
        },
    ],
    "ignore_labels": [],
}


def _assess(
    feedback: dict[str, Any] | None = None,
    *,
    pr: OpenPullRequest | None = None,
    events: list[EventData] | None = None,
    trusted: frozenset[str] = frozenset(),
    issue: IssueData | None = None,
    errors: dict[str, Exception] | None = None,
    first_hit_only: bool = True,
) -> tuple[PrHealth, MagicMock]:
    """Run ``assess_pr`` against a clean ``PullRequestCache`` mock.

    The PR (default: ``PR``) is mergeable, CI is green and there are no
    final alerts; ``feedback`` (default: empty) and ``events`` feed the
    review-comments check. ``errors`` maps a ``pr_cache`` method name to the
    exception it raises. ``first_hit_only`` is passed through to ``assess_pr``.

    Returns:
        ``(health, pr_cache)``.
    """
    pr_cache = MagicMock()
    pr_cache.find_pr.return_value = PR if pr is None else pr
    pr_cache.mergeable_state.return_value = "clean"
    pr_cache.ci_status.return_value = {
        "run": {"status": "completed", "conclusion": "success"},
        "jobs": [],
    }
    pr_cache.alerts.return_value = {"alerts": [], "skipped": None, "final": True}
    pr_cache.feedback.return_value = (
        _empty_pr_feedback() if feedback is None else feedback
    )
    pr_cache.label_events.return_value = events or []
    for name, error in (errors or {}).items():
        getattr(pr_cache, name).side_effect = error
    branch_cache = MagicMock()
    branch_cache.lookup.return_value = BranchLookup("found", "1-fix")

    health = assess_pr(
        _make_issue(20) if issue is None else issue,
        branch_cache=branch_cache,
        pr_cache=pr_cache,
        trusted=trusted,
        review_label_name=REVIEW_LABEL,
        created_label_name=CREATED_LABEL,
        first_hit_only=first_hit_only,
    )
    return health, pr_cache
