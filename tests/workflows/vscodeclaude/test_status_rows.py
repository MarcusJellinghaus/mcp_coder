"""Tests for ``status_rows``: which status rows are listed and their actions."""

from dataclasses import replace

import pytest

from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.vscodeclaude.status import status_rows
from mcp_coder.workflows.vscodeclaude.types import (
    Decision,
    SessionAction,
    SessionAssessment,
    StatusRow,
    VSCodeClaudeSession,
)
from tests.github_factories import make_issue_data
from tests.workflows.vscodeclaude.conftest import (
    make_assessment,
    make_session_at,
    make_signals,
)


def _issue(number: int, status: str = "status-07:code-review") -> IssueData:
    return make_issue_data(number=number, title=f"Issue {number}", labels=[status])


def _rows(
    sessions: list[VSCodeClaudeSession] | None = None,
    assessments: dict[str, SessionAssessment] | None = None,
    eligible: list[tuple[str, IssueData]] | None = None,
    *,
    without_branch: set[tuple[str, int]] | None = None,
    untrusted: set[tuple[str, int]] | None = None,
    to_be_deleted: set[str] | None = None,
    repo_filter: str | None = None,
) -> list[StatusRow]:
    return status_rows(
        sessions or [],
        assessments or {},
        eligible or [],
        without_branch or set(),
        untrusted or set(),
        to_be_deleted or set(),
        repo_filter=repo_filter,
    )


def _closed_missing(assessment: SessionAssessment) -> SessionAssessment:
    return replace(
        assessment,
        signals=make_signals(folder_exists=False),
        issue_state=replace(assessment.issue_state, is_open=False),
    )


class TestSessionRows:
    """Rows built from sessions and their assessments."""

    def test_session_row_carries_key_folder_kind_and_texts(self) -> None:
        session = make_session_at("/work/issue-42", issue_number=42)
        assessment = replace(make_assessment("/work/issue-42"), git_status="Clean")

        rows = _rows([session], {"/work/issue-42": assessment})

        assert rows == [
            StatusRow(
                repo_full_name="owner/repo",
                number=42,
                folder="/work/issue-42",
                kind=SessionAction.RESTART,
                status="status-07:code-review",
                git="Clean",
                vscode="Closed (no_match)",
                action="-> Restart",
            )
        ]

    def test_skip_row_shows_reason(self) -> None:
        session = make_session_at("/work/issue-42")
        assessment = replace(
            make_assessment("/work/issue-42"),
            decision=Decision(
                action=SessionAction.SKIP, reason="Dirty", destructive=False
            ),
        )

        rows = _rows([session], {"/work/issue-42": assessment})

        assert len(rows) == 1
        row = rows[0]
        assert row.kind == SessionAction.SKIP
        assert row.action == "!! Dirty"

    def test_session_without_assessment_not_listed(self) -> None:
        assert not _rows([make_session_at("/work/issue-42")], {})

    def test_soft_deleted_session_dropped_and_issue_becomes_create(self) -> None:
        session = make_session_at("/work/issue-42", issue_number=42)

        rows = _rows(
            [session],
            {"/work/issue-42": make_assessment("/work/issue-42")},
            [("owner/repo", _issue(42))],
            to_be_deleted={"issue-42"},
        )

        assert len(rows) == 1
        assert rows[0].folder is None
        assert rows[0].kind == "create"
        assert rows[0].action == "-> Create and start"

    def test_closed_inactive_missing_session_not_listed(self) -> None:
        session = make_session_at("/work/issue-42")
        assessment = _closed_missing(make_assessment("/work/issue-42"))

        assert not _rows([session], {"/work/issue-42": assessment})

    def test_live_zombie_listed(self) -> None:
        session = make_session_at("/work/issue-42")
        assessment = _closed_missing(
            make_assessment(
                "/work/issue-42",
                active=True,
                action=SessionAction.INVESTIGATE_ZOMBIE,
            )
        )

        rows = _rows([session], {"/work/issue-42": assessment})

        assert len(rows) == 1
        row = rows[0]
        assert row.kind == SessionAction.INVESTIGATE_ZOMBIE
        assert row.status == "(Closed) status-07:code-review"
        assert row.vscode == "Running (zombie: title)"
        assert row.action == "-> Investigate zombie"

    def test_session_issue_not_repeated_as_eligible(self) -> None:
        session = make_session_at("/work/issue-42", issue_number=42)

        rows = _rows(
            [session],
            {"/work/issue-42": make_assessment("/work/issue-42")},
            [("owner/repo", _issue(42))],
        )

        assert [row.folder for row in rows] == ["/work/issue-42"]

    @pytest.mark.parametrize(
        ("decided", "text"),
        [
            (SessionAction.DELETE, "-> Delete (with --cleanup)"),
            (SessionAction.KEEP_ACTIVE, "(active)"),
        ],
    )
    def test_action_text(self, decided: SessionAction, text: str) -> None:
        session = make_session_at("/work/issue-42")
        assessment = make_assessment("/work/issue-42", action=decided)

        rows = _rows([session], {"/work/issue-42": assessment})

        assert [(row.kind, row.action) for row in rows] == [(decided, text)]

    def test_running_session_shows_winning_rule(self) -> None:
        session = make_session_at("/work/issue-42")
        assessment = make_assessment(
            "/work/issue-42", active=True, action=SessionAction.KEEP_ACTIVE
        )

        rows = _rows([session], {"/work/issue-42": assessment})

        assert [row.vscode for row in rows] == ["Running (title)"]

    def test_closed_issue_with_existing_folder_listed(self) -> None:
        session = make_session_at("/work/issue-42")
        base = make_assessment("/work/issue-42")
        assessment = replace(base, issue_state=replace(base.issue_state, is_open=False))

        rows = _rows([session], {"/work/issue-42": assessment})

        assert [row.status for row in rows] == ["(Closed) status-07:code-review"]

    def test_stale_status_shows_target(self) -> None:
        session = make_session_at("/work/issue-42")
        base = make_assessment("/work/issue-42")
        assessment = replace(
            base,
            issue_state=replace(
                base.issue_state,
                is_stale=True,
                stale_target="status-08:ready-pr",
            ),
        )

        rows = _rows([session], {"/work/issue-42": assessment})

        assert [row.status for row in rows] == ["-> status-08:ready-pr"]


class TestNoSessionRows:
    """Rows for eligible issues that have no session."""

    def test_kinds_and_texts(self) -> None:
        eligible = [
            ("owner/repo", _issue(1, "status-04:plan-review")),
            ("owner/repo", _issue(2, "status-10:pr-created")),
            ("owner/repo", _issue(3, "status-07:code-review")),
            ("owner/repo", _issue(4, "status-07:code-review")),
            ("owner/repo", _issue(5, "status-11q:issue-your-turn")),
        ]

        rows = _rows(
            eligible=eligible,
            without_branch={("owner/repo", 1)},
            untrusted={("owner/repo", 4)},
        )

        assert [(row.number, row.kind, row.action) for row in rows] == [
            (1, "needs_branch", "-> Needs branch"),
            (2, "awaiting_merge", "(awaiting merge)"),
            (3, "create", "-> Create and start"),
            (
                4,
                "create_untrusted",
                "-> Create and start (untrusted body: review-only)",
            ),
            (5, "awaiting_merge", "(your turn: answer or approve on GitHub)"),
        ]
        for row in rows:
            assert row.folder is None
            assert row.git == row.vscode == "-"
            assert row.repo_full_name == "owner/repo"

    def test_status_01_without_branch_stays_create(self) -> None:
        rows = _rows(
            eligible=[("owner/repo", _issue(1, "status-01:created"))],
            without_branch={("owner/repo", 1)},
        )

        assert [(row.kind, row.action) for row in rows] == [
            ("create", "-> Create and start")
        ]

    def test_untrusted_key_marks_only_create_rows(self) -> None:
        session = make_session_at("/work/issue-1", issue_number=1)
        eligible = [
            ("owner/repo", _issue(2, "status-04:plan-review")),
            ("owner/repo", _issue(3, "status-10:pr-created")),
        ]

        rows = _rows(
            [session],
            {"/work/issue-1": make_assessment("/work/issue-1")},
            eligible,
            without_branch={("owner/repo", 2)},
            untrusted={("owner/repo", number) for number in (1, 2, 3)},
        )

        assert [(row.number, row.kind, row.action) for row in rows] == [
            (1, SessionAction.RESTART, "-> Restart"),
            (2, "needs_branch", "-> Needs branch"),
            (3, "awaiting_merge", "(awaiting merge)"),
        ]

    def test_no_input_gives_no_rows(self) -> None:
        assert _rows() == []  # pylint: disable=use-implicit-booleaness-not-comparison


class TestRepoFilter:
    """``repo_filter`` matches the short repo name in both loops."""

    def test_filter_applies_to_sessions_and_eligible_issues(self) -> None:
        kept = make_session_at("/work/repo-1", issue_number=1)
        dropped = make_session_at("/work/other-2", issue_number=2)
        dropped["repo"] = "owner/other"

        rows = _rows(
            [kept, dropped],
            {
                "/work/repo-1": make_assessment("/work/repo-1"),
                "/work/other-2": make_assessment("/work/other-2"),
            },
            [("owner/repo", _issue(3)), ("owner/other", _issue(4))],
            repo_filter="repo",
        )

        assert [(row.repo_full_name, row.number) for row in rows] == [
            ("owner/repo", 1),
            ("owner/repo", 3),
        ]
