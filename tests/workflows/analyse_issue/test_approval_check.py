"""Tests for ``check_approval`` and ``open_blockers`` (the I/O around the decision)."""

from pathlib import Path
from typing import Any, NamedTuple, cast
from unittest.mock import MagicMock

import pytest

from mcp_coder.config.label_config import (
    build_label_lookups,
    get_labels_config_path,
    load_label_catalogue,
    load_labels_config,
)
from mcp_coder.mcp_workspace_github import CommentData, IssueData
from mcp_coder.workflow_utils.runtime import RunContext
from mcp_coder.workflows.analyse_issue import approval
from mcp_coder.workflows.analyse_issue.definition import (
    ANALYSE_ISSUE_AUTO,
    BUSY_AUTO_LABEL_ID,
    SUCCESS_LABEL_ID,
)
from mcp_coder.workflows.analyse_issue.llm import AnalysisResult

ISSUE_NUMBER = 42
FULL_NAME = "Owner/Repo"
TRUSTED = frozenset({"alice"})

_CONFIG = load_labels_config(get_labels_config_path())
ID_TO_NAME = build_label_lookups(_CONFIG)["id_to_name"]
BUSY_NAME = ID_TO_NAME[BUSY_AUTO_LABEL_ID]
EPIC_NAME = next(
    spec.name for spec in load_label_catalogue().ignore_labels if spec.epic
)

DRAFT_NONE = "## Summary\n\nA thing.\n\n## Open questions\n\nNone.\n"
DRAFT_QUESTIONS = "## Summary\n\nA thing.\n\n## Open questions\n\n1. Which one?\n"


class _Ref(NamedTuple):
    repo_full_name: str
    number: int
    state: str


def _issue(**overrides: Any) -> IssueData:
    data: dict[str, Any] = {
        "number": ISSUE_NUMBER,
        "title": "Issue title",
        "body": "Body",
        "state": "open",
        "labels": [BUSY_NAME],
        "assignees": [],
        "user": "alice",
        "created_at": None,
        "updated_at": None,
        "url": f"https://github.com/{FULL_NAME}/issues/{ISSUE_NUMBER}",
        "locked": False,
        "author_association": "OWNER",
        "blocked_by_open": 0,
    }
    data.update(overrides)
    return cast(IssueData, data)


def _comment(
    comment_id: int,
    body: str = "answer",
    user: str = "alice",
    association: str = "OWNER",
) -> CommentData:
    return CommentData(
        id=comment_id,
        body=body,
        user=user,
        created_at=None,
        updated_at=None,
        url=f"https://example.test/c/{comment_id}",
        author_association=association,
    )


ANSWERS = [_comment(10), _comment(12)]
COMMENTS = [
    _comment(10),
    _comment(11, user="mallory", association="NONE"),
    _comment(12),
]


@pytest.fixture(name="run")
def fixture_run(tmp_path: Path) -> RunContext:
    return RunContext(
        project_dir=tmp_path,
        issue_number=ISSUE_NUMBER,
        provider="claude",
        mcp_config=None,
        settings_file=None,
        update_issue_labels=True,
        post_issue_comments=True,
        start_time=0.0,
        definition=ANALYSE_ISSUE_AUTO,
    )


@pytest.fixture(name="manager")
def fixture_manager(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    manager = MagicMock()
    manager.repo_identifier.full_name = FULL_NAME
    manager.get_comments_or_raise.return_value = list(COMMENTS)
    manager.list_dependencies.return_value = []
    monkeypatch.setattr(approval, "IssueManager", MagicMock(return_value=manager))
    return manager


def _check(
    run: RunContext,
    *,
    written: IssueData | None = None,
    start: IssueData | None = None,
    result: AnalysisResult | None = None,
    checkout_changed: bool = False,
    other_base_branch: bool = False,
) -> tuple[str | None, str | None]:
    return approval.check_approval(
        run,
        start=start or _issue(labels=[ID_TO_NAME["created"]]),
        written=written or _issue(),
        answers=list(ANSWERS),
        last_read_id=None,
        trusted=TRUSTED,
        result=result
        or AnalysisResult(draft=DRAFT_NONE, questions_left_out=0, dismissed=True),
        checkout_changed=checkout_changed,
        other_base_branch=other_base_branch,
    )


def _not_approved(line: str | None, reason: str) -> None:
    assert line == (
        f"Not approved automatically: {reason}; the issue is back with you."
    )


class TestCheckApproval:
    """Facts gathered from the read-back issue and the second comment read."""

    def test_happy_path_approves(self, run: RunContext, manager: MagicMock) -> None:
        label_id, line = _check(run)

        assert label_id == "awaiting_planning"
        assert line == (
            "Approved automatically: status set to "
            f"`{ID_TO_NAME['awaiting_planning']}`."
        )
        manager.get_comments_or_raise.assert_called_once_with(ISSUE_NUMBER)
        manager.list_dependencies.assert_not_called()

    def test_open_blockers_park_the_issue(
        self, run: RunContext, manager: MagicMock
    ) -> None:
        manager.list_dependencies.return_value = [
            _Ref("owner/repo", 3, "open"),
            _Ref("owner/repo", 4, "closed"),
            _Ref("other/repo", 5, "open"),
        ]

        label_id, line = _check(run, written=_issue(blocked_by_open=2))

        assert label_id == "analysed_awaiting_blocker"
        assert line == (
            "Approved automatically: status set to "
            f"`{ID_TO_NAME['analysed_awaiting_blocker']}`. "
            "Open blockers: #3, other/repo#5."
        )
        manager.list_dependencies.assert_called_once_with(
            FULL_NAME, ISSUE_NUMBER, "blocked_by"
        )

    def test_failed_blocker_list_names_the_count(
        self, run: RunContext, manager: MagicMock
    ) -> None:
        manager.list_dependencies.side_effect = RuntimeError("boom")

        label_id, line = _check(run, written=_issue(blocked_by_open=2))

        assert label_id == "analysed_awaiting_blocker"
        assert line is not None
        assert line.endswith("Open blockers: 2 issue(s).")

    def test_failed_comment_read_is_not_approved(
        self, run: RunContext, manager: MagicMock
    ) -> None:
        manager.get_comments_or_raise.side_effect = RuntimeError("boom")

        label_id, line = _check(run)

        assert label_id == SUCCESS_LABEL_ID
        _not_approved(line, approval.REASON_COMMENTS_UNREADABLE)

    def test_failed_manager_is_not_approved(
        self, run: RunContext, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            approval, "IssueManager", MagicMock(side_effect=RuntimeError("boom"))
        )

        label_id, line = _check(run)

        assert label_id == SUCCESS_LABEL_ID
        _not_approved(line, approval.REASON_COMMENTS_UNREADABLE)

    @pytest.mark.parametrize(
        "comments",
        [
            [*COMMENTS, _comment(13)],
            [
                _comment(10),
                _comment(11, "x", "mallory", "NONE"),
                _comment(12, "edited"),
            ],
        ],
        ids=["new trusted comment", "edited answer"],
    )
    def test_changed_answers_are_not_approved(
        self, run: RunContext, manager: MagicMock, comments: list[CommentData]
    ) -> None:
        manager.get_comments_or_raise.return_value = comments

        label_id, line = _check(run)

        assert label_id == SUCCESS_LABEL_ID
        _not_approved(line, approval.REASON_ANSWERS_CHANGED)

    def test_new_untrusted_comment_does_not_block(
        self, run: RunContext, manager: MagicMock
    ) -> None:
        manager.get_comments_or_raise.return_value = [
            *COMMENTS,
            _comment(13, user="mallory", association="NONE"),
        ]

        label_id, _ = _check(run)

        assert label_id == "awaiting_planning"

    def test_new_analyse_auto_command_does_not_block(
        self, run: RunContext, manager: MagicMock
    ) -> None:
        manager.get_comments_or_raise.return_value = [
            *COMMENTS,
            _comment(13, body=" /analyse_auto\n"),
        ]

        label_id, _ = _check(run)

        assert label_id == "awaiting_planning"

    def test_changed_title_is_not_approved(
        self, run: RunContext, manager: MagicMock
    ) -> None:
        label_id, line = _check(run, written=_issue(title="Other title"))

        assert label_id == SUCCESS_LABEL_ID
        _not_approved(line, approval.REASON_TITLE_CHANGED)

    def test_lower_case_epic_label_is_not_approved(
        self, run: RunContext, manager: MagicMock
    ) -> None:
        written = _issue(labels=[BUSY_NAME, EPIC_NAME.lower()])

        label_id, line = _check(run, written=written)

        assert label_id == SUCCESS_LABEL_ID
        _not_approved(line, approval.REASON_EPIC)

    def test_untrusted_author_is_not_approved(
        self, run: RunContext, manager: MagicMock
    ) -> None:
        written = _issue(user="mallory", author_association="NONE")

        label_id, line = _check(run, written=written)

        assert label_id == SUCCESS_LABEL_ID
        _not_approved(line, approval.REASON_AUTHOR_UNTRUSTED)

    def test_open_questions_are_not_approved(
        self, run: RunContext, manager: MagicMock
    ) -> None:
        result = AnalysisResult(
            draft=DRAFT_QUESTIONS, questions_left_out=0, dismissed=True
        )

        label_id, line = _check(run, result=result)

        assert label_id == SUCCESS_LABEL_ID
        _not_approved(line, approval.REASON_OPEN_QUESTIONS)

    @pytest.mark.parametrize(
        ("checkout_changed", "other_base_branch", "reason"),
        [
            (True, False, approval.REASON_CHECKOUT_CHANGED),
            (False, True, approval.REASON_OTHER_BASE_BRANCH),
        ],
    )
    def test_checkout_facts_are_passed_on(  # pylint: disable=too-many-arguments
        self,
        run: RunContext,
        manager: MagicMock,
        checkout_changed: bool,
        other_base_branch: bool,
        reason: str,
    ) -> None:
        label_id, line = _check(
            run, checkout_changed=checkout_changed, other_base_branch=other_base_branch
        )

        assert label_id == SUCCESS_LABEL_ID
        _not_approved(line, reason)

    @pytest.mark.parametrize(
        "written",
        [
            _issue(state="closed"),
            _issue(labels=[ID_TO_NAME["created"]]),
            _issue(labels=[BUSY_NAME, ID_TO_NAME["created"]]),
        ],
        ids=["closed", "other status", "second status label"],
    )
    def test_changed_status_sets_nothing(
        self, run: RunContext, manager: MagicMock, written: IssueData
    ) -> None:
        assert _check(run, written=written) == (None, None)


class TestOpenBlockers:
    """Open blockers for the summary line; never raises."""

    def test_empty_list_falls_back_to_count(
        self, run: RunContext, manager: MagicMock
    ) -> None:
        manager.list_dependencies.return_value = [_Ref("owner/repo", 3, "closed")]

        assert approval.open_blockers(run, 1) == "1 issue(s)"

    def test_failed_manager_falls_back_to_count(
        self, run: RunContext, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            approval, "IssueManager", MagicMock(side_effect=RuntimeError("boom"))
        )

        assert approval.open_blockers(run, 3) == "3 issue(s)"
