"""Tests for the analyse-issue workflow script and entry point."""

import dataclasses
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast
from unittest.mock import ANY, MagicMock, patch

import pytest

from mcp_coder.mcp_workspace_github import CommentData, IssueData
from mcp_coder.workflow_utils.failure_handling import WorkflowAbort
from mcp_coder.workflows.analyse_issue import core, run_analyse_issue_workflow
from mcp_coder.workflows.analyse_issue.body import RunKind
from mcp_coder.workflows.analyse_issue.comments import RunSummary, summary_marker
from mcp_coder.workflows.analyse_issue.definition import (
    ANALYSE_ISSUE,
    ANALYSE_ISSUE_AUTO,
    SUCCESS_LABEL_ID,
)
from mcp_coder.workflows.analyse_issue.finish import WriteOutcome
from mcp_coder.workflows.analyse_issue.llm import AnalysisResult
from mcp_coder.workflows.analyse_issue.steps import LinkedIssues, Snapshot

CORE = "mcp_coder.workflows.analyse_issue.core"
HANDLE_FAILURE = "mcp_coder.workflow_utils.failure_handling.handle_workflow_failure"
BRANCH_HEAD = "mcp_coder.workflow_utils.failure_handling._branch_head"
PROJECT_DIR = Path("/fake/project")
ISSUE_NUMBER = 42
DRAFT = "## Open questions\n\n1. Which one?\n"

STEP_NAMES = [
    "require_trusted_body",
    "require_valid_base_branch",
    "read_comments",
    "token_user",
    "require_known_layout",
    "trusted_logins",
    "read_linked_issues",
    "checkout_snapshot",
    "analyse_with_llm",
    "build_body",
    "write_body",
    "post_rerun_notice",
    "check_approval",
    "post_summary",
    "finish",
]


def _issue(**overrides: Any) -> IssueData:
    data: dict[str, Any] = {
        "number": ISSUE_NUMBER,
        "title": "Issue title",
        "body": "Just an idea",
        "state": "open",
        "labels": [],
        "assignees": [],
        "user": "alice",
        "created_at": None,
        "updated_at": None,
        "url": f"https://github.com/owner/repo/issues/{ISSUE_NUMBER}",
        "locked": False,
        "author_association": "OWNER",
    }
    data.update(overrides)
    return cast(IssueData, data)


def _comment(
    comment_id: int, user: str = "alice", association: str = "OWNER"
) -> CommentData:
    return CommentData(
        id=comment_id,
        body="answer",
        user=user,
        created_at=None,
        updated_at=None,
        url=f"https://github.com/owner/repo/issues/{ISSUE_NUMBER}#c{comment_id}",
        author_association=association,
    )


SNAPSHOT = Snapshot(branch="main", head="abc", status=([], [], []))
LINKED = LinkedIssues(
    texts=["#7 Parent\nbody"], unreadable=[8], unlisted=[9], blockers_unreadable=True
)
COMMENTS = [
    _comment(10),
    _comment(11, user="mallory", association="NONE"),
    _comment(12),
]
WRITTEN = _issue(body="NEW BODY")
APPROVED_LINE = "Approved automatically: status set to `status-02:awaiting-planning`."


@pytest.fixture(name="steps")
def steps_fixture() -> Iterator[MagicMock]:
    """Patch every step where ``core`` looks it up; record the call order."""
    manager = MagicMock()
    defaults: dict[str, dict[str, Any]] = {
        "read_comments": {"return_value": COMMENTS},
        "token_user": {"return_value": "bot"},
        "trusted_logins": {"return_value": frozenset({"alice"})},
        "read_linked_issues": {"return_value": LINKED},
        "checkout_snapshot": {"side_effect": [SNAPSHOT, SNAPSHOT]},
        "analyse_with_llm": {
            "return_value": AnalysisResult(draft=DRAFT, questions_left_out=2)
        },
        "build_body": {"return_value": "NEW BODY"},
        "write_body": {"return_value": (WriteOutcome.WRITTEN, WRITTEN)},
        "check_approval": {"return_value": ("awaiting_planning", APPROVED_LINE)},
        "finish": {"return_value": 0},
    }
    patchers = [
        patch(f"{CORE}.{name}", **defaults.get(name, {})) for name in STEP_NAMES
    ]
    for name, patcher in zip(STEP_NAMES, patchers, strict=True):
        manager.attach_mock(patcher.start(), name)
    try:
        yield manager
    finally:
        for patcher in patchers:
            patcher.stop()


def _names(manager: MagicMock) -> list[str]:
    return [c[0] for c in manager.mock_calls]


def _run(start: IssueData | None = None, *, auto: bool = False) -> int:
    run = MagicMock(name="run")
    run.definition = ANALYSE_ISSUE_AUTO if auto else ANALYSE_ISSUE
    return core.analyse_issue(run, start=start or _issue())


def _summary(steps: MagicMock) -> RunSummary:
    summary = steps.post_summary.call_args[0][1]
    assert isinstance(summary, RunSummary)
    return summary


class TestAnalyseIssue:
    """The script's step order and end branches."""

    def test_happy_path_order_and_summary(self, steps: MagicMock) -> None:
        steps.finish.return_value = 7

        assert _run() == 7

        assert _names(steps) == [
            "require_trusted_body",
            "require_valid_base_branch",
            "read_comments",
            "token_user",
            "require_known_layout",
            "trusted_logins",
            "read_linked_issues",
            "checkout_snapshot",
            "analyse_with_llm",
            "checkout_snapshot",
            "build_body",
            "write_body",
            "post_summary",
            "finish",
        ]
        assert steps.require_known_layout.call_args[0][1] is RunKind.FIRST
        answers = steps.analyse_with_llm.call_args[0][3]
        assert [a["id"] for a in answers] == [10, 12]
        assert steps.write_body.call_args[0][2] == "NEW BODY"
        assert _summary(steps) == RunSummary(
            answer_urls=[COMMENTS[0]["url"], COMMENTS[2]["url"]],
            comments_read=3,
            last_read_id=12,
            open_questions=1,
            questions_left_out=2,
            unreadable_links=[8],
            unlisted_links=[9],
            blockers_unreadable=True,
            checkout_changed=False,
            other_base_branch=None,
        )
        steps.finish.assert_called_once_with(ANY, SUCCESS_LABEL_ID)
        steps.check_approval.assert_not_called()

    def test_body_changed_posts_notice_and_finishes(self, steps: MagicMock) -> None:
        steps.write_body.return_value = (WriteOutcome.BODY_CHANGED, _issue())
        steps.finish.return_value = 1

        assert _run() == 1

        assert _names(steps)[-3:] == ["write_body", "post_rerun_notice", "finish"]
        steps.post_summary.assert_not_called()

    def test_closed_or_moved_returns_zero(self, steps: MagicMock) -> None:
        steps.write_body.return_value = (WriteOutcome.CLOSED_OR_MOVED, _issue())

        assert _run() == 0

        assert _names(steps)[-1] == "write_body"
        steps.post_rerun_notice.assert_not_called()
        steps.post_summary.assert_not_called()
        steps.finish.assert_not_called()

    @pytest.mark.parametrize(
        "after",
        [
            Snapshot(branch="main", head="def", status=([], [], [])),
            Snapshot(branch="main", head="abc", status=([], ["a.py"], [])),
            Snapshot(branch="main", head="abc", status=None),
        ],
    )
    def test_checkout_changed(self, steps: MagicMock, after: Snapshot) -> None:
        steps.checkout_snapshot.side_effect = [SNAPSHOT, after]

        _run()

        assert _summary(steps).checkout_changed is True

    def test_status_unread_before_counts_as_changed(self, steps: MagicMock) -> None:
        unread = Snapshot(branch="main", head="abc", status=None)
        steps.checkout_snapshot.side_effect = [unread, unread]

        _run()

        assert _summary(steps).checkout_changed is True

    @pytest.mark.parametrize(
        "unread",
        [
            Snapshot(branch=None, head="abc", status=([], [], [])),
            Snapshot(branch="main", head=None, status=([], [], [])),
            Snapshot(branch=None, head=None, status=([], [], [])),
        ],
    )
    def test_branch_or_head_unread_both_times_counts_as_changed(
        self, steps: MagicMock, unread: Snapshot
    ) -> None:
        steps.checkout_snapshot.side_effect = [unread, unread]

        _run()

        assert _summary(steps).checkout_changed is True

    def test_comments_read_counts_only_comments_after_marker(
        self, steps: MagicMock
    ) -> None:
        summary = _comment(11, user="bot")
        summary["body"] = summary_marker(10)
        steps.read_comments.return_value = [
            _comment(9),
            _comment(10),
            summary,
            _comment(12),
        ]

        _run()

        result = _summary(steps)
        assert result.comments_read == 2
        assert result.last_read_id == 12
        assert result.answer_urls == [
            f"https://github.com/owner/repo/issues/{ISSUE_NUMBER}#c12"
        ]

    @pytest.mark.parametrize(
        ("base_branch", "expected"),
        [("main", None), ("develop", "develop"), (None, None)],
    )
    def test_other_base_branch(
        self, steps: MagicMock, base_branch: str | None, expected: str | None
    ) -> None:
        _run(_issue(base_branch=base_branch))

        assert _summary(steps).other_base_branch == expected


class TestAutoApproval:
    """Auto mode: write, check the approval, post the summary, set the label."""

    def test_order_and_final_label(self, steps: MagicMock) -> None:
        steps.finish.return_value = 3

        assert _run(auto=True) == 3

        assert _names(steps)[-4:] == [
            "write_body",
            "check_approval",
            "post_summary",
            "finish",
        ]
        assert steps.finish.call_args[0][1] == "awaiting_planning"
        assert _summary(steps).approval_line == APPROVED_LINE

    def test_check_approval_receives_the_run_facts(self, steps: MagicMock) -> None:
        steps.checkout_snapshot.side_effect = [
            SNAPSHOT,
            Snapshot(branch="main", head="def", status=([], [], [])),
        ]
        start = _issue(base_branch="develop")

        _run(start, auto=True)

        kwargs = steps.check_approval.call_args[1]
        assert kwargs["start"] is start
        assert kwargs["written"] is WRITTEN
        assert [a["id"] for a in kwargs["answers"]] == [10, 12]
        assert kwargs["last_read_id"] is None
        assert kwargs["trusted"] == frozenset({"alice"})
        assert kwargs["result"] is steps.analyse_with_llm.return_value
        assert kwargs["checkout_changed"] is True
        assert kwargs["other_base_branch"] is True

    def test_status_changed_posts_summary_without_label(self, steps: MagicMock) -> None:
        steps.check_approval.return_value = (None, None)

        assert _run(auto=True) == 0

        assert _names(steps)[-2:] == ["check_approval", "post_summary"]
        assert _summary(steps).approval_line is None
        steps.finish.assert_not_called()

    @pytest.mark.parametrize(
        "outcome", [WriteOutcome.CLOSED_OR_MOVED, WriteOutcome.BODY_CHANGED]
    )
    def test_no_check_without_a_write(
        self, steps: MagicMock, outcome: WriteOutcome
    ) -> None:
        steps.write_body.return_value = (outcome, _issue())

        _run(auto=True)

        steps.check_approval.assert_not_called()
        steps.post_summary.assert_not_called()


class TestRunAnalyseIssueWorkflow:
    """The entry point: claim, then the runtime."""

    def test_refused_start_returns_one(self) -> None:
        with (
            patch(f"{CORE}.claim_issue", return_value=None) as mock_claim,
            patch(f"{CORE}.run_workflow") as mock_run,
        ):
            assert run_analyse_issue_workflow(ISSUE_NUMBER, PROJECT_DIR, "claude") == 1

        mock_claim.assert_called_once_with(PROJECT_DIR, ISSUE_NUMBER, "issue_analysing")
        mock_run.assert_not_called()

    def test_auto_approve_claims_with_auto_busy_label(self) -> None:
        start = _issue()
        with (
            patch(f"{CORE}.claim_issue", return_value=start) as mock_claim,
            patch(f"{CORE}.run_workflow", return_value=0) as mock_run,
        ):
            rc = run_analyse_issue_workflow(
                ISSUE_NUMBER, PROJECT_DIR, "claude", auto_approve=True
            )

        assert rc == 0
        mock_claim.assert_called_once_with(
            PROJECT_DIR, ISSUE_NUMBER, "issue_analysing_auto"
        )
        assert mock_run.call_args[0][0].definition is ANALYSE_ISSUE_AUTO

    def test_run_context_and_script(self) -> None:
        start = _issue()
        with (
            patch(f"{CORE}.claim_issue", return_value=start),
            patch(f"{CORE}.run_workflow", return_value=5) as mock_run,
        ):
            rc = run_analyse_issue_workflow(
                ISSUE_NUMBER, PROJECT_DIR, "claude", "mcp.json", "settings.json"
            )

        assert rc == 5
        run, script = mock_run.call_args[0]
        assert run.project_dir == PROJECT_DIR
        assert run.issue_number == ISSUE_NUMBER
        assert run.provider == "claude"
        assert run.mcp_config == "mcp.json"
        assert run.settings_file == "settings.json"
        assert run.update_issue_labels is True
        assert run.post_issue_comments is True
        assert run.definition is ANALYSE_ISSUE
        assert script.func is core.analyse_issue
        assert script.keywords == {"start": start}

    @pytest.mark.parametrize(
        ("auto_approve", "busy_label_id"),
        [(False, "issue_analysing"), (True, "issue_analysing_auto")],
    )
    def test_abort_is_reported_without_llm_call(
        self, auto_approve: bool, busy_label_id: str
    ) -> None:
        normal = dataclasses.replace(
            ANALYSE_ISSUE, abort_report_guard=lambda _run: True
        )
        auto = dataclasses.replace(
            ANALYSE_ISSUE_AUTO, abort_report_guard=lambda _run: True
        )
        abort = WorkflowAbort("general", "Trust check", "not trusted")
        with (
            patch(f"{CORE}.ANALYSE_ISSUE", normal),
            patch(f"{CORE}.ANALYSE_ISSUE_AUTO", auto),
            patch(f"{CORE}.claim_issue", return_value=_issue()),
            patch(f"{CORE}.require_trusted_body", side_effect=abort),
            patch(f"{CORE}.analyse_with_llm") as mock_llm,
            patch(HANDLE_FAILURE) as mock_handle,
            patch(BRANCH_HEAD, return_value=(None, None)),
        ):
            rc = run_analyse_issue_workflow(
                ISSUE_NUMBER, PROJECT_DIR, "claude", auto_approve=auto_approve
            )

        assert rc == 1
        mock_llm.assert_not_called()
        mock_handle.assert_called_once()
        failure = mock_handle.call_args[0][0]
        assert failure.category == "issue_analysis_failed"
        assert failure.stage == "Trust check"
        assert mock_handle.call_args[1]["from_label_id"] == busy_label_id
        assert mock_handle.call_args[1]["issue_number"] == ISSUE_NUMBER
