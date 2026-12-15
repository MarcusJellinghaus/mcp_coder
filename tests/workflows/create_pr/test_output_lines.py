"""OUTPUT-level start and end lines of the create-pr workflow."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.config.label_config import (
    build_label_lookups,
    get_labels_config_path,
    load_labels_config,
)
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.rebase import RebaseOutcome
from mcp_coder.workflow_utils.runtime import RunContext
from mcp_coder.workflows.create_pr.core import (
    post_creation_checks,
    run_create_pr_workflow,
)
from mcp_coder.workflows.create_pr.definition import PHASE_B
from mcp_coder.workflows.create_pr.post_creation import check_mergeability_and_ci
from mcp_coder.workflows.create_pr.pr_ops import (
    _add_pr_assignee_best_effort,
    _cleanup_commit_push,
)
from mcp_coder.workflows.create_pr.pre_creation import _rebase_if_needed
from tests.section_pattern import SECTION_PATTERN

_CORE = "mcp_coder.workflows.create_pr.core"
_STEPS = "mcp_coder.workflows.create_pr.steps"
_PR_OPS = "mcp_coder.workflows.create_pr.pr_ops"
_PRE = "mcp_coder.workflows.create_pr.pre_creation"
_POST = "mcp_coder.workflows.create_pr.post_creation"
_BRANCH_STEPS = "mcp_coder.workflow_steps.branch"
_REBASE = "mcp_coder.workflow_steps.rebase.git_only"
_LABELS = "mcp_coder.workflow_utils.label_transitions"
_PR = {"number": 42, "url": "https://github.com/test/repo/pull/42"}
_END = "Create PR workflow completed successfully!"


def _output(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == OUTPUT]


def _phase_b_run(*, issue_number: int | None, **flags: bool) -> RunContext:
    """A phase B run context for ``/test``."""
    return RunContext(
        project_dir=Path("/test"),
        issue_number=issue_number,
        provider="claude",
        mcp_config=None,
        settings_file=None,
        update_issue_labels=flags.get("update_issue_labels", False),
        post_issue_comments=flags.get("post_issue_comments", False),
        start_time=0.0,
        definition=PHASE_B,
        auto_merge=flags.get("auto_merge", False),
    )


@contextmanager
def _phase_b_patches() -> Iterator[None]:
    """Phase B without GitHub: clean PR, CI not verified, HEAD unchanged."""
    with (
        patch(f"{_CORE}.check_mergeability_and_ci", return_value=("pr_created", None)),
        patch(f"{_BRANCH_STEPS}.get_latest_commit_sha", return_value="abc123"),
    ):
        yield


@pytest.fixture
def phase_b_mocks() -> Iterator[None]:
    """Phase B without GitHub."""
    with _phase_b_patches():
        yield


@contextmanager
def _phase_a_patches() -> Iterator[None]:
    """Phase A for a new PR, rebase check excluded: every step succeeds."""
    with (
        patch(f"{_STEPS}._find_open_pr", return_value=None),
        patch(f"{_STEPS}.check_prerequisites", return_value=True),
        patch(f"{_STEPS}.generate_pr_summary", return_value=("Title", "Body")),
        patch(f"{_PR_OPS}.cleanup_repository", return_value=True),
        patch(f"{_PR_OPS}.is_working_directory_clean", return_value=False),
        patch(
            f"{_PR_OPS}.commit_all_changes",
            return_value={"success": True, "commit_hash": "abc123"},
        ),
        patch(f"{_PR_OPS}.git_push", return_value={"success": True}),
        patch(f"{_STEPS}.create_pull_request", return_value=(_PR, None)),
        patch(f"{_STEPS}.get_current_branch_name", return_value="5-feat"),
        patch(f"{_POST}.get_current_branch_name", return_value="5-feat"),
        patch(f"{_STEPS}.detect_base_branch", return_value="main"),
        patch(f"{_STEPS}._add_pr_assignee_best_effort"),
    ):
        yield


@pytest.fixture
def phase_a_mocks() -> Iterator[None]:
    """Phase A for a new PR: every step succeeds, cleanup has changes."""
    with (
        _phase_b_patches(),
        _phase_a_patches(),
        patch(f"{_STEPS}._rebase_if_needed"),
    ):
        yield


class TestStartLines:
    """Stage start lines open a Jenkins console section; the end line does not."""

    @pytest.mark.usefixtures("phase_a_mocks")
    def test_new_pr_run(self, caplog: pytest.LogCaptureFixture) -> None:
        """Steps 1-5 and the post-creation checks line match the section pattern."""
        caplog.set_level(OUTPUT)

        assert run_create_pr_workflow(Path("/test"), "claude") == 0

        lines = _output(caplog)
        starts = [m for m in lines if SECTION_PATTERN.search(m)]
        assert starts == [
            "PR creation step 1/5: Checking prerequisites...",
            "PR creation step 2/5: Generating PR summary...",
            "PR creation step 3/5: Cleaning up repository...",
            "PR creation step 4/5: Pushing commits...",
            "PR creation step 5/5: Creating pull request...",
            "PR creation: post-creation checks",
        ]
        assert _END in lines
        assert not SECTION_PATTERN.search(_END)

    @pytest.mark.usefixtures("phase_a_mocks")
    def test_cleanup_commit_uses_label(self) -> None:
        """The cleanup commit message carries the stage label."""
        with patch(
            f"{_PR_OPS}.commit_all_changes",
            return_value={"success": True, "commit_hash": "abc123"},
        ) as mock_commit:
            assert run_create_pr_workflow(Path("/test"), "claude") == 0

        mock_commit.assert_called_once_with(
            "PR creation: remove pr_info/", Path("/test")
        )

    @pytest.mark.usefixtures("phase_b_mocks")
    def test_resume_run(self, caplog: pytest.LogCaptureFixture) -> None:
        """An open PR → resume line and post-creation checks line."""
        caplog.set_level(OUTPUT)
        with (
            patch(f"{_STEPS}._find_open_pr", return_value=_PR),
            patch(f"{_POST}.get_current_branch_name", return_value="5-feat"),
        ):
            assert run_create_pr_workflow(Path("/test"), "claude") == 0

        starts = [m for m in _output(caplog) if SECTION_PATTERN.search(m)]
        assert starts == [
            "PR creation: PR #42 already exists - resuming at post-creation checks",
            "PR creation: post-creation checks",
        ]

    def test_unknown_branch_in_phase_b(self, caplog: pytest.LogCaptureFixture) -> None:
        """No current branch → post-creation checks line is still logged."""
        caplog.set_level(OUTPUT)
        with (
            patch(f"{_STEPS}._find_open_pr", return_value=_PR),
            patch(f"{_POST}.get_current_branch_name", return_value=None),
            patch(f"{_CORE}.check_mergeability_and_ci") as check,
        ):
            assert run_create_pr_workflow(Path("/test"), "claude") == 0

        check.assert_not_called()
        assert "PR creation: post-creation checks" in _output(caplog)

    def test_behind_base_rebase_line(self, caplog: pytest.LogCaptureFixture) -> None:
        """Branch behind its base → labelled rebase start line."""
        caplog.set_level(OUTPUT)
        with (
            patch(f"{_PRE}.get_current_branch_name", return_value="5-feat"),
            patch(f"{_PRE}.detect_base_branch", return_value="main"),
            patch(f"{_PRE}.needs_rebase", return_value=(True, "behind")),
            patch(f"{_REBASE}.get_latest_commit_sha", return_value="before"),
            patch(
                f"{_REBASE}.attempt_rebase_and_push",
                return_value=RebaseOutcome(reason="ok", base_branch="main"),
            ),
        ):
            _rebase_if_needed(Path("/test"))

        lines = _output(caplog)
        assert lines == ["PR creation: rebase onto origin/main"]
        assert SECTION_PATTERN.search("PR creation: rebase onto origin/main")
        assert not [m for m in lines if m.startswith("Branch is behind")]
        assert not [r for r in caplog.records if "Rebase result" in r.getMessage()]

    def _rebase_with(
        self, outcome: RebaseOutcome, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(OUTPUT)
        with (
            patch(f"{_PRE}.get_current_branch_name", return_value="5-feat"),
            patch(f"{_PRE}.detect_base_branch", return_value="main"),
            patch(f"{_PRE}.needs_rebase", return_value=(True, "behind")),
            patch(f"{_REBASE}.get_latest_commit_sha", return_value="before"),
            patch(f"{_REBASE}.attempt_rebase_and_push", return_value=outcome),
        ):
            _rebase_if_needed(Path("/test"))

    def test_pre_conflict_outcome_line(self, caplog: pytest.LogCaptureFixture) -> None:
        """A conflict → one plain OUTPUT line, no WARNING, not a section start."""
        self._rebase_with(
            RebaseOutcome("conflict", "main", "abc1234", ("a.py",)), caplog
        )

        line = (
            "Before PR creation: rebase stopped on conflicts "
            "(likely in 1 file(s): a.py); continuing without rebase"
        )
        assert _output(caplog) == ["PR creation: rebase onto origin/main", line]
        assert not [r for r in caplog.records if r.levelno >= logging.WARNING]
        assert not SECTION_PATTERN.search(line)

    def test_pre_dirty_tree_is_warning(self, caplog: pytest.LogCaptureFixture) -> None:
        """A dirty_tree outcome logs its line at WARNING."""
        self._rebase_with(RebaseOutcome("dirty_tree", "main", None, ("x.py",)), caplog)

        records = [
            r for r in caplog.records if r.getMessage().startswith("Before PR creation")
        ]
        assert [(r.levelno, r.getMessage()) for r in records] == [
            (
                logging.WARNING,
                "Before PR creation: uncommitted changes in the working tree; "
                "continuing without rebase",
            )
        ]


class TestAutoMergeEndLine:
    """The auto-merge path logs the end line only when the merge finished fine."""

    @pytest.mark.parametrize(("rc", "logged"), [(0, True), (1, False)])
    def test_end_line_follows_finish_auto_merge(
        self, rc: int, logged: bool, caplog: pytest.LogCaptureFixture
    ) -> None:
        """finish_auto_merge → 0 logs the end line; → 1 does not."""
        caplog.set_level(OUTPUT)
        finish = MagicMock(return_value=rc)
        with (
            patch(
                f"{_CORE}.check_mergeability_and_ci",
                return_value=("pr_created", "abc123"),
            ),
            patch(f"{_BRANCH_STEPS}.get_latest_commit_sha", return_value="abc123"),
            patch(f"{_POST}.run_auto_merge"),
            patch(f"{_POST}.finish_auto_merge", finish),
        ):
            result = post_creation_checks(
                _phase_b_run(issue_number=5, update_issue_labels=True, auto_merge=True)
            )

        assert result == rc
        finish.assert_called_once()
        assert (_END in _output(caplog)) is logged


_SHA = "abc1234def5678"
_ISSUE = 5
_MOVED_TO_INFO = [
    "Starting create PR workflow...",
    "Using project directory: ",
    "Branch linked to issue #5",
    "Committing cleanup changes...",
    "Cleanup committed: abc123",
    "Commits pushed successfully",
]


def _label_name(label_id: str) -> str:
    lookups = build_label_lookups(load_labels_config(get_labels_config_path()))
    name: str = lookups["id_to_name"][label_id]
    return name


def _ci_manager(conclusion: str) -> MagicMock:
    """CIResultsManager class mock whose latest run on _SHA has ``conclusion``."""
    manager_cls = MagicMock()
    manager_cls.return_value.get_latest_ci_status.return_value = {
        "run": {
            "status": "completed",
            "conclusion": conclusion,
            "commit_sha": _SHA,
            "run_ids": [1],
        },
        "jobs": [],
    }
    return manager_cls


class TestLineLevels:
    """Detail lines are at INFO; the PR is summarised in two OUTPUT lines."""

    @pytest.mark.usefixtures("phase_a_mocks")
    def test_moved_lines_are_info(self, caplog: pytest.LogCaptureFixture) -> None:
        """Workflow start, linkage, cleanup and push lines log at INFO only."""
        caplog.set_level(logging.INFO)
        with patch(f"{_STEPS}.validate_branch_issue_linkage", return_value=_ISSUE):
            assert run_create_pr_workflow(Path("/test"), "claude") == 0

        for prefix in _MOVED_TO_INFO:
            levels = [
                r.levelno for r in caplog.records if r.getMessage().startswith(prefix)
            ]
            assert levels == [logging.INFO], prefix

    @pytest.mark.usefixtures("phase_a_mocks")
    def test_two_pr_lines(self, caplog: pytest.LogCaptureFixture) -> None:
        """PR number/title and URL/branches are the only PR detail lines."""
        caplog.set_level(OUTPUT)

        assert run_create_pr_workflow(Path("/test"), "claude") == 0

        pr_lines = [m for m in _output(caplog) if m.startswith("PR ")]
        assert pr_lines == [
            "PR creation step 1/5: Checking prerequisites...",
            "PR creation step 2/5: Generating PR summary...",
            "PR creation step 3/5: Cleaning up repository...",
            "PR creation step 4/5: Pushing commits...",
            "PR creation step 5/5: Creating pull request...",
            "PR #42: Title",
            f"PR URL: {_PR['url']} (5-feat → main)",
            "PR creation: post-creation checks",
        ]

    @pytest.mark.parametrize("state", ["clean", "dirty"])
    def test_cleanup_variants_are_info(
        self, state: str, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Both 'No cleanup changes' variants log at INFO."""
        caplog.set_level(logging.INFO)
        with (
            patch(f"{_PR_OPS}.cleanup_repository", return_value=True),
            patch(
                f"{_PR_OPS}.is_working_directory_clean", return_value=state == "clean"
            ),
            patch(
                f"{_PR_OPS}.commit_all_changes",
                return_value={"success": False, "error": "No staged files"},
            ),
            patch(f"{_PR_OPS}.git_push", return_value={"success": True}),
        ):
            assert _cleanup_commit_push(Path("/test")) is None

        records = [
            r for r in caplog.records if r.getMessage().startswith("No cleanup changes")
        ]
        assert [r.levelno for r in records] == [logging.INFO]

    def test_assignee_line_is_info(self, caplog: pytest.LogCaptureFixture) -> None:
        """The PR assignee line logs at INFO."""
        caplog.set_level(logging.INFO)
        with (
            patch(f"{_PR_OPS}.get_repo_flag", return_value=True),
            patch(f"{_PR_OPS}.get_authenticated_username", return_value="bot"),
            patch(f"{_PR_OPS}.PullRequestManager"),
        ):
            _add_pr_assignee_best_effort(Path("/test"), 42)

        records = [
            r for r in caplog.records if r.getMessage() == "Assigned PR #42 to bot"
        ]
        assert [r.levelno for r in records] == [logging.INFO]


class TestPhaseBCiLines:
    """Phase B logs its CI result at OUTPUT; mergeable_state stays at INFO."""

    def _run(self) -> tuple[str, str | None]:
        return check_mergeability_and_ci(_phase_b_run(issue_number=_ISSUE), "5-feat")

    def test_ci_passed_at_output(self, caplog: pytest.LogCaptureFixture) -> None:
        """CI passing → CI_PASSED line at OUTPUT; mergeable_state at INFO."""
        caplog.set_level(logging.INFO)
        with (
            patch(f"{_POST}.poll_mergeable_state", return_value="clean"),
            patch(f"{_POST}.CIResultsManager", _ci_manager("success")),
            patch(f"{_POST}.get_latest_commit_sha", return_value=_SHA),
        ):
            assert self._run() == ("pr_created", _SHA)

        assert _output(caplog) == ["CI_PASSED: Pipeline succeeded (sha: abc1234)"]
        state = [
            r for r in caplog.records if r.getMessage() == "PR mergeable_state: clean"
        ]
        assert [r.levelno for r in state] == [logging.INFO]

    def test_ci_manager_error_at_output(self, caplog: pytest.LogCaptureFixture) -> None:
        """CI manager creation failing → CI_API_ERROR line at OUTPUT."""
        caplog.set_level(OUTPUT)
        with (
            patch(f"{_POST}.poll_mergeable_state", return_value="clean"),
            patch(f"{_POST}.CIResultsManager", side_effect=RuntimeError("boom")),
        ):
            assert self._run() == ("pr_created", None)

        assert _output(caplog) == ["CI_API_ERROR: could not create CI manager (boom)"]

    def test_post_conflict_outcome_line(self, caplog: pytest.LogCaptureFixture) -> None:
        """Dirty PR, rebase conflict → plain outcome line, then the hand-off line."""
        caplog.set_level(OUTPUT)
        with (
            patch(f"{_POST}.poll_mergeable_state", side_effect=["dirty", "dirty"]),
            patch(
                f"{_REBASE}.attempt_rebase_and_push",
                return_value=RebaseOutcome("conflict", "main", "abc1234", ("a.py",)),
            ),
            patch(f"{_REBASE}.get_latest_commit_sha", return_value=_SHA),
            patch(f"{_POST}.get_latest_commit_sha", return_value=_SHA),
        ):
            assert self._run() == ("merge_conflict", None)

        assert _output(caplog) == [
            "After PR creation: rebase stopped on conflicts "
            "(likely in 1 file(s): a.py); continuing without rebase",
            "PR still has merge conflicts after rebase; skipping CI wait; "
            "handing to fix-conflict",
        ]
        assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


def test_create_pr_output_line_set(caplog: pytest.LogCaptureFixture) -> None:
    """A new-PR run with failing CI logs exactly this OUTPUT line set."""
    caplog.set_level(OUTPUT)
    issue_manager_cls = MagicMock()
    issue_manager_cls.return_value.transition_issue_label.return_value = True
    with (
        _phase_a_patches(),
        patch(f"{_STEPS}.validate_branch_issue_linkage", return_value=_ISSUE),
        patch(f"{_PRE}.get_current_branch_name", return_value="5-feat"),
        patch(f"{_PRE}.detect_base_branch", return_value="main"),
        patch(f"{_PRE}.needs_rebase", return_value=(False, "up to date")),
        patch(f"{_POST}.poll_mergeable_state", return_value="clean"),
        patch(f"{_POST}.CIResultsManager", _ci_manager("failure")),
        patch(f"{_POST}.get_latest_commit_sha", return_value=_SHA),
        patch(f"{_BRANCH_STEPS}.get_latest_commit_sha", return_value=_SHA),
        patch(f"{_BRANCH_STEPS}.refresh_pr_description") as refresh,
        patch(f"{_LABELS}.IssueManager", issue_manager_cls),
    ):
        rc = run_create_pr_workflow(
            Path("/test"), "claude", update_issue_labels=True, auto_merge=False
        )

    assert rc == 0
    refresh.assert_not_called()
    lines = _output(caplog)
    assert lines == [
        "PR creation step 1/5: Checking prerequisites...",
        "PR creation step 2/5: Generating PR summary...",
        "PR creation step 3/5: Cleaning up repository...",
        "PR creation step 4/5: Pushing commits...",
        "PR creation step 5/5: Creating pull request...",
        "PR #42: Title",
        f"PR URL: {_PR['url']} (5-feat → main)",
        "PR creation: post-creation checks",
        "CI run completed with conclusion: failure (sha: abc1234)",
        f"Successfully updated issue #{_ISSUE} label: "
        f"{_label_name('pr_creating')} → {_label_name('failing_ci')}",
        _END,
    ]
    starts = [m for m in lines if SECTION_PATTERN.search(m)]
    assert starts == lines[:5] + ["PR creation: post-creation checks"]
