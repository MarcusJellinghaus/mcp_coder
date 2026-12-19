"""Tests for the input steps of the analyse-issue workflow."""

import logging
from pathlib import Path
from typing import Any, cast
from unittest.mock import MagicMock

import pytest

from mcp_coder.config.label_config import (
    build_label_lookups,
    get_labels_config_path,
    load_labels_config,
)
from mcp_coder.llm.interface import LLMTimeoutError
from mcp_coder.mcp_workspace_github import (
    BodyTrust,
    BodyTrustResult,
    CommentData,
    GitHubRateLimitError,
    IssueData,
)
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_utils.failure_handling import WorkflowAbort
from mcp_coder.workflow_utils.runtime import RunContext
from mcp_coder.workflows.analyse_issue import steps
from mcp_coder.workflows.analyse_issue.body import (
    ORIGINAL_END,
    ORIGINAL_START,
    RunKind,
)
from mcp_coder.workflows.analyse_issue.definition import (
    ACCEPTED_LABEL_IDS,
    ANALYSE_ISSUE,
    BUSY_LABEL_ID,
)
from mcp_coder.workflows.analyse_issue.llm import (
    AnalysisError,
    AnalysisFailure,
    AnalysisResult,
)

ISSUE_NUMBER = 42
FULL_NAME = "Owner/Repo"
SECRET = "SECRET-BODY-TEXT"

_LOOKUPS = build_label_lookups(load_labels_config(get_labels_config_path()))
ID_TO_NAME = _LOOKUPS["id_to_name"]

DRAFT = """## Summary

Add a thing.

## Open questions

None.

## Decided

- Use X.

## Decisions

- X is used."""


def _issue(**overrides: Any) -> IssueData:
    data: dict[str, Any] = {
        "number": ISSUE_NUMBER,
        "title": "Issue title",
        "body": f"Body {SECRET}",
        "state": "open",
        "labels": [ID_TO_NAME["created"]],
        "assignees": [],
        "user": "alice",
        "created_at": None,
        "updated_at": None,
        "url": f"https://github.com/{FULL_NAME}/issues/{ISSUE_NUMBER}",
        "locked": False,
        "author_association": "OWNER",
    }
    data.update(overrides)
    return cast(IssueData, data)


def _comment(comment_id: int, body: str = "text") -> CommentData:
    return CommentData(
        id=comment_id,
        body=body,
        user="alice",
        created_at=None,
        updated_at=None,
        url=f"https://example.test/c/{comment_id}",
        author_association="OWNER",
    )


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
        definition=ANALYSE_ISSUE,
    )


@pytest.fixture(name="manager")
def fixture_manager(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    manager = MagicMock()
    manager.repo_identifier.full_name = FULL_NAME
    manager.repo_identifier.hostname = "github.com"
    manager.list_dependencies.return_value = []
    monkeypatch.setattr(steps, "IssueManager", MagicMock(return_value=manager))
    return manager


@pytest.fixture(name="trust")
def fixture_trust(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    mock = MagicMock(return_value=BodyTrustResult(status=BodyTrust.TRUSTED, reason=""))
    monkeypatch.setattr(steps, "evaluate_body_trust", mock)
    return mock


@pytest.fixture(name="label_update")
def fixture_label_update(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    mock = MagicMock(return_value=True)
    monkeypatch.setattr(steps, "update_workflow_label", mock)
    return mock


@pytest.fixture(name="trusted", autouse=True)
def fixture_trusted(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    mock = MagicMock(return_value=frozenset())
    monkeypatch.setattr(steps, "get_trusted_commenters", mock)
    return mock


def _rate_limit() -> GitHubRateLimitError:
    return GitHubRateLimitError("rate limited")


# --- claim_issue -----------------------------------------------------------


class TestClaimIssue:
    @pytest.mark.parametrize("label_id", ACCEPTED_LABEL_IDS)
    def test_accepted_label_claims(
        self,
        tmp_path: Path,
        manager: MagicMock,
        label_update: MagicMock,
        label_id: str,
    ) -> None:
        issue = _issue(labels=[ID_TO_NAME[label_id], "enhancement"])
        manager.get_issue_or_raise.return_value = issue

        assert steps.claim_issue(tmp_path, ISSUE_NUMBER, BUSY_LABEL_ID) is issue
        label_update.assert_called_once_with(
            manager,
            from_label_id=label_id,
            to_label_id=BUSY_LABEL_ID,
            validated_issue_number=ISSUE_NUMBER,
            log_level=OUTPUT,
        )

    @pytest.mark.parametrize(
        "issue",
        [
            _issue(state="closed"),
            _issue(labels=[ID_TO_NAME["implementing"]]),
            _issue(labels=[ID_TO_NAME["created"], ID_TO_NAME["issue_your_turn"]]),
            _issue(labels=[]),
        ],
        ids=["closed", "wrong_status", "two_status_labels", "no_status_label"],
    )
    def test_not_claimable(
        self,
        tmp_path: Path,
        manager: MagicMock,
        label_update: MagicMock,
        issue: IssueData,
    ) -> None:
        manager.get_issue_or_raise.return_value = issue

        assert steps.claim_issue(tmp_path, ISSUE_NUMBER, BUSY_LABEL_ID) is None
        label_update.assert_not_called()

    def test_read_error(
        self, tmp_path: Path, manager: MagicMock, label_update: MagicMock
    ) -> None:
        manager.get_issue_or_raise.side_effect = RuntimeError("boom")

        assert steps.claim_issue(tmp_path, ISSUE_NUMBER, BUSY_LABEL_ID) is None
        label_update.assert_not_called()

    def test_read_rate_limit(
        self, tmp_path: Path, manager: MagicMock, label_update: MagicMock
    ) -> None:
        manager.get_issue_or_raise.side_effect = _rate_limit()

        assert steps.claim_issue(tmp_path, ISSUE_NUMBER, BUSY_LABEL_ID) is None
        label_update.assert_not_called()

    def test_manager_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            steps, "IssueManager", MagicMock(side_effect=ValueError("no repo"))
        )

        assert steps.claim_issue(tmp_path, ISSUE_NUMBER, BUSY_LABEL_ID) is None

    def test_label_update_false(
        self, tmp_path: Path, manager: MagicMock, label_update: MagicMock
    ) -> None:
        manager.get_issue_or_raise.return_value = _issue()
        label_update.return_value = False

        assert steps.claim_issue(tmp_path, ISSUE_NUMBER, BUSY_LABEL_ID) is None

    def test_label_update_rate_limit(
        self, tmp_path: Path, manager: MagicMock, label_update: MagicMock
    ) -> None:
        manager.get_issue_or_raise.return_value = _issue()
        label_update.side_effect = _rate_limit()

        assert steps.claim_issue(tmp_path, ISSUE_NUMBER, BUSY_LABEL_ID) is None


# --- require_trusted_body --------------------------------------------------


class TestRequireTrustedBody:
    def test_trusted(
        self, run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        issue = _issue()
        steps.require_trusted_body(run, issue)
        trust.assert_called_once_with(manager, issue)

    @pytest.mark.parametrize("status", [BodyTrust.UNTRUSTED, BodyTrust.LOOKUP_FAILED])
    def test_not_trusted(
        self,
        run: RunContext,
        manager: MagicMock,
        trust: MagicMock,
        status: BodyTrust,
    ) -> None:
        trust.return_value = BodyTrustResult(status=status, reason=SECRET)

        with pytest.raises(WorkflowAbort) as info:
            steps.require_trusted_body(run, _issue())

        assert info.value.reason == "general"
        assert info.value.message == (
            "The issue body is not from a trusted author; nothing was rewritten"
        )
        assert SECRET not in info.value.message

    def test_rate_limit(
        self, run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        trust.side_effect = _rate_limit()

        with pytest.raises(WorkflowAbort) as info:
            steps.require_trusted_body(run, _issue())

        assert info.value.reason == "general"
        assert SECRET not in info.value.message
        assert isinstance(info.value.__cause__, GitHubRateLimitError)


# --- require_valid_base_branch ---------------------------------------------


class TestRequireValidBaseBranch:
    def test_error_set(self, run: RunContext) -> None:
        issue = _issue(base_branch=None, base_branch_error=f"bad {SECRET}")

        with pytest.raises(WorkflowAbort) as info:
            steps.require_valid_base_branch(run, issue)

        assert info.value.message == "The `### Base Branch` section is malformed"
        assert SECRET not in info.value.message

    @pytest.mark.parametrize("extra", [{}, {"base_branch_error": None}])
    def test_no_error(self, run: RunContext, extra: dict[str, Any]) -> None:
        steps.require_valid_base_branch(run, _issue(**extra))


# --- read_comments / token_user / trusted_logins ---------------------------


class TestReads:
    def test_read_comments(self, run: RunContext, manager: MagicMock) -> None:
        comments = [_comment(1), _comment(2)]
        manager.get_comments_or_raise.return_value = comments

        assert steps.read_comments(run) == comments
        manager.get_comments_or_raise.assert_called_once_with(ISSUE_NUMBER)

    @pytest.mark.parametrize("error", [RuntimeError(SECRET), _rate_limit()])
    def test_read_comments_error(
        self, run: RunContext, manager: MagicMock, error: Exception
    ) -> None:
        manager.get_comments_or_raise.side_effect = error

        with pytest.raises(WorkflowAbort) as info:
            steps.read_comments(run)

        assert info.value.reason == "general"
        assert info.value.message == "The issue comments could not be read"
        assert info.value.__cause__ is error

    def test_token_user(
        self,
        run: RunContext,
        manager: MagicMock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        lookup = MagicMock(return_value="bot-user")
        monkeypatch.setattr(steps, "get_authenticated_username", lookup)

        assert steps.token_user(run) == "bot-user"
        lookup.assert_called_once_with("github.com")

    def test_token_user_error(
        self,
        run: RunContext,
        manager: MagicMock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(
            steps,
            "get_authenticated_username",
            MagicMock(side_effect=ValueError(SECRET)),
        )

        with pytest.raises(WorkflowAbort) as info:
            steps.token_user(run)

        assert info.value.message == "The GitHub token user could not be read"

    def test_trusted_logins(self, run: RunContext, trusted: MagicMock) -> None:
        trusted.return_value = frozenset({"bob"})
        assert steps.trusted_logins(run) == frozenset({"bob"})

    def test_trusted_logins_error(self, run: RunContext, trusted: MagicMock) -> None:
        trusted.side_effect = OSError(SECRET)

        with pytest.raises(WorkflowAbort) as info:
            steps.trusted_logins(run)

        assert SECRET not in info.value.message


# --- require_known_layout --------------------------------------------------


class TestRequireKnownLayout:
    def test_invalid(self, run: RunContext) -> None:
        with pytest.raises(WorkflowAbort) as info:
            steps.require_known_layout(run, RunKind.INVALID)
        assert info.value.message == "The Original idea markers are missing or broken"

    @pytest.mark.parametrize("kind", [RunKind.FIRST, RunKind.LATER])
    def test_known(self, run: RunContext, kind: RunKind) -> None:
        steps.require_known_layout(run, kind)


# --- checkout_snapshot -----------------------------------------------------


@pytest.fixture(name="git")
def fixture_git(monkeypatch: pytest.MonkeyPatch) -> dict[str, MagicMock]:
    mocks = {
        "get_current_branch_name": MagicMock(return_value="main"),
        "get_latest_commit_sha": MagicMock(return_value="abc123"),
        "get_working_tree_status": MagicMock(
            return_value={
                "success": True,
                "staged": ["a.py"],
                "modified": ["b.py"],
                "untracked": ["c.py"],
            }
        ),
    }
    for name, mock in mocks.items():
        monkeypatch.setattr(steps, name, mock)
    return mocks


class TestCheckoutSnapshot:
    def test_all_parts(self, run: RunContext, git: dict[str, MagicMock]) -> None:
        snapshot = steps.checkout_snapshot(run)

        assert snapshot == steps.Snapshot(
            branch="main", head="abc123", status=(["a.py"], ["b.py"], ["c.py"])
        )

    @pytest.mark.parametrize(
        "name, field",
        [
            ("get_current_branch_name", "branch"),
            ("get_latest_commit_sha", "head"),
            ("get_working_tree_status", "status"),
        ],
    )
    def test_part_raises(
        self, run: RunContext, git: dict[str, MagicMock], name: str, field: str
    ) -> None:
        git[name].side_effect = RuntimeError("git broke")

        snapshot = steps.checkout_snapshot(run)

        assert getattr(snapshot, field) is None
        others = {"branch", "head", "status"} - {field}
        assert all(getattr(snapshot, other) is not None for other in others)

    def test_status_not_successful(
        self, run: RunContext, git: dict[str, MagicMock]
    ) -> None:
        git["get_working_tree_status"].return_value = {
            "success": False,
            "staged": [],
            "modified": [],
            "untracked": [],
        }

        snapshot = steps.checkout_snapshot(run)

        assert snapshot.status is None
        assert snapshot.branch == "main"
        assert snapshot.head == "abc123"


# --- read_linked_issues ----------------------------------------------------


def _ref(repo: str, number: int) -> MagicMock:
    ref = MagicMock()
    ref.repo_full_name = repo
    ref.number = number
    return ref


def _linked_reader(issues: dict[int, IssueData | Exception]) -> Any:
    def read(number: int) -> IssueData:
        value = issues[number]
        if isinstance(value, Exception):
            raise value
        return value

    return read


class TestReadLinkedIssues:
    def test_order_and_cross_repo_skipped(
        self, run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        issue = _issue(
            body="See #3 and other/repo#9 and #42 and #3.",
            parent={"repo": "owner/repo", "number": 1},
        )
        manager.list_dependencies.return_value = [
            _ref("someone/else", 8),
            _ref("OWNER/REPO", 2),
        ]
        manager.get_issue_or_raise.side_effect = _linked_reader(
            {n: _issue(number=n, title=f"T{n}", body=f"B{n}") for n in (1, 2, 3)}
        )

        linked = steps.read_linked_issues(run, issue)

        manager.list_dependencies.assert_called_once_with(
            FULL_NAME, ISSUE_NUMBER, "blocked_by"
        )
        assert linked == steps.LinkedIssues(
            texts=["#1 T1\nB1", "#2 T2\nB2", "#3 T3\nB3"],
            unreadable=[],
            unlisted=[],
            blockers_unreadable=False,
        )

    def test_cross_repo_parent_skipped(
        self, run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        issue = _issue(body="", parent={"repo": "other/repo", "number": 1})

        linked = steps.read_linked_issues(run, issue)

        assert linked.texts == []
        manager.get_issue_or_raise.assert_not_called()

    def test_cap_and_unlisted(
        self, run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        numbers = list(range(100, 108))
        issue = _issue(body=" ".join(f"#{n}" for n in numbers))
        manager.get_issue_or_raise.side_effect = _linked_reader(
            {n: _issue(number=n, title="T", body="B") for n in numbers}
        )

        linked = steps.read_linked_issues(run, issue)

        assert len(linked.texts) == steps.MAX_LINKED_ISSUES
        assert linked.unlisted == numbers[steps.MAX_LINKED_ISSUES :]
        assert manager.get_issue_or_raise.call_count == steps.MAX_LINKED_ISSUES

    def test_unreadable_and_untrusted(
        self, run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        issue = _issue(body="#5 #6 #7")
        untrusted = _issue(number=6, body=SECRET)
        manager.get_issue_or_raise.side_effect = _linked_reader(
            {
                5: RuntimeError("gone"),
                6: untrusted,
                7: _issue(number=7, title="T7", body="B7"),
            }
        )

        def body_trust(_manager: Any, data: IssueData) -> BodyTrustResult:
            if data is untrusted:
                return BodyTrustResult(status=BodyTrust.UNTRUSTED, reason="")
            return BodyTrustResult(status=BodyTrust.TRUSTED, reason="")

        trust.side_effect = body_trust

        linked = steps.read_linked_issues(run, issue)

        assert linked.texts == ["#7 T7\nB7"]
        assert linked.unreadable == [5, 6]
        assert all(SECRET not in text for text in linked.texts)

    def test_pull_request_reference_skipped_and_reported(
        self, run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        issue = _issue(body="#5 #6")
        manager.get_issue_or_raise.side_effect = _linked_reader(
            {
                5: _issue(
                    number=5,
                    title="PR",
                    body=SECRET,
                    url=f"https://github.com/{FULL_NAME}/pull/5",
                ),
                6: _issue(number=6, title="T6", body="B6"),
            }
        )

        linked = steps.read_linked_issues(run, issue)

        assert linked.texts == ["#6 T6\nB6"]
        assert linked.unreadable == [5]
        assert all(SECRET not in text for text in linked.texts)

    def test_untrusted_author_title_withheld(
        self, run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        issue = _issue(body="#5")
        manager.get_issue_or_raise.return_value = _issue(
            number=5,
            title=SECRET,
            body="B5",
            user="stranger",
            author_association="NONE",
        )

        linked = steps.read_linked_issues(run, issue)

        assert linked.texts == ["#5 (title withheld)\nB5"]

    def test_blocker_list_error(
        self, run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        issue = _issue(body="#5")
        manager.list_dependencies.side_effect = RuntimeError("boom")
        manager.get_issue_or_raise.return_value = _issue(number=5, title="T", body="B")

        linked = steps.read_linked_issues(run, issue)

        assert linked.blockers_unreadable is True
        assert linked.texts == ["#5 T\nB"]


# --- analyse_with_llm ------------------------------------------------------

NO_LINKS = steps.LinkedIssues(
    texts=["#7 T\nB"], unreadable=[], unlisted=[], blockers_unreadable=False
)


@pytest.fixture(name="analyse")
def fixture_analyse(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    mock = MagicMock(return_value=AnalysisResult(DRAFT, 0))
    monkeypatch.setattr(steps, "analyse", mock)
    return mock


class TestAnalyseWithLlm:
    def test_first_run_input(self, run: RunContext, analyse: MagicMock) -> None:
        issue = _issue(body="Idea text\n\n## Decisions\n\n- keep")
        answers = [_comment(5, "answer five")]

        result = steps.analyse_with_llm(run, issue, RunKind.FIRST, answers, NO_LINKS)

        assert result == AnalysisResult(DRAFT, 0)
        args = analyse.call_args.args
        assert args[:4] == (run.project_dir, "claude", None, None)
        data = args[4]
        assert data.issue_number == ISSUE_NUMBER
        assert data.first_run is True
        assert data.issue_text.startswith("Issue title\n\n")
        assert data.recognised_sections == "## Decisions\n\n- keep"
        assert data.answers == ["answer five"]
        assert data.linked == ["#7 T\nB"]

    def test_later_run_has_no_recognised_sections(
        self, run: RunContext, analyse: MagicMock
    ) -> None:
        steps.analyse_with_llm(run, _issue(), RunKind.LATER, [], NO_LINKS)

        data = analyse.call_args.args[4]
        assert data.first_run is False
        assert data.recognised_sections == ""

    def test_untrusted_author_title_withheld(
        self, run: RunContext, analyse: MagicMock
    ) -> None:
        issue = _issue(title="TITLE-SECRET", user="stranger", author_association="NONE")

        steps.analyse_with_llm(run, issue, RunKind.LATER, [], NO_LINKS)

        data = analyse.call_args.args[4]
        assert data.issue_text.startswith("(title withheld)\n\n")
        assert "TITLE-SECRET" not in data.issue_text

    def test_timeout(self, run: RunContext, analyse: MagicMock) -> None:
        analyse.side_effect = LLMTimeoutError(SECRET)

        with pytest.raises(WorkflowAbort) as info:
            steps.analyse_with_llm(run, _issue(), RunKind.LATER, [], NO_LINKS)

        assert info.value.reason == "timeout"
        assert ANALYSE_ISSUE.failure_labels[info.value.reason] == (
            "issue_analysis_timeout"
        )
        assert info.value.message == "The LLM session failed"

    @pytest.mark.parametrize(
        ("cause", "message"),
        [
            (
                AnalysisFailure.LAYOUT,
                "The draft did not meet the layout rules after the repairs",
            ),
            (
                AnalysisFailure.VERDICT,
                "The supervisor gave no valid verdict after the repairs",
            ),
            (AnalysisFailure.SESSION, "An LLM turn left no session to resume"),
        ],
    )
    def test_analysis_error_message_per_cause(
        self,
        run: RunContext,
        analyse: MagicMock,
        cause: AnalysisFailure,
        message: str,
    ) -> None:
        analyse.side_effect = AnalysisError(SECRET, cause)

        with pytest.raises(WorkflowAbort) as info:
            steps.analyse_with_llm(run, _issue(), RunKind.LATER, [], NO_LINKS)

        assert info.value.reason == "general"
        assert info.value.stage == "Analysis"
        assert info.value.message == message
        assert SECRET not in info.value.message

    def test_logs_progress(
        self,
        run: RunContext,
        analyse: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        with caplog.at_level(OUTPUT):
            steps.analyse_with_llm(run, _issue(), RunKind.LATER, [], NO_LINKS)

        assert any(r.levelno == OUTPUT for r in caplog.records)
        assert all(SECRET not in r.getMessage() for r in caplog.records)


# --- build_body ------------------------------------------------------------


class TestBuildBody:
    def test_first_run(self, run: RunContext) -> None:
        issue = _issue(
            body="My idea\n\n### Base Branch\n\nfeature-x\n",
            base_branch="feature-x",
        )

        body = steps.build_body(run, issue, RunKind.FIRST, DRAFT)

        assert f"{ORIGINAL_START}\nMy idea\n{ORIGINAL_END}" in body
        assert "### Base Branch\n\nfeature-x" in body

    def test_later_run_keeps_original(self, run: RunContext) -> None:
        original = "Original line 1\r\n  line 2"
        issue = _issue(
            body=f"## Summary\n\nx\n\n{ORIGINAL_START}\n{original}\n{ORIGINAL_END}\n",
            base_branch=None,
        )

        body = steps.build_body(run, issue, RunKind.LATER, DRAFT)

        assert f"{ORIGINAL_START}\n{original}\n{ORIGINAL_END}" in body
        assert "### Base Branch" not in body

    def test_base_branch_mismatch(
        self, run: RunContext, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(steps, "base_branch_matches", MagicMock(return_value=False))

        with pytest.raises(WorkflowAbort) as info:
            steps.build_body(run, _issue(base_branch="main"), RunKind.FIRST, DRAFT)

        assert info.value.message == (
            "The rewritten body would change the base branch; nothing was written"
        )


def test_issue_data_reexported() -> None:
    assert "IssueData" in steps.__all__
    assert steps.IssueData is IssueData


def test_logger_name() -> None:
    assert logging.getLogger(steps.__name__) is steps.logger
