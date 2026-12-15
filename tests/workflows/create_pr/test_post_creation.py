"""Tests for create_pr post-creation (phase B): its steps and its script."""

import logging
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.rebase import (
    BRANCH_MOVED_NEXT_STEP,
    BRANCH_MOVED_REASON,
    RebaseOutcome,
    rebase_and_push_or_reset,
)
from mcp_coder.workflow_utils.runtime import RunContext
from mcp_coder.workflows.create_pr.core import post_creation_checks
from mcp_coder.workflows.create_pr.definition import PHASE_B
from mcp_coder.workflows.create_pr.post_creation import check_mergeability_and_ci

_MODULE = "mcp_coder.workflows.create_pr.post_creation"
_CORE = "mcp_coder.workflows.create_pr.core"
_BRANCH_STEPS = "mcp_coder.workflow_steps.branch"
_NOTICES = "mcp_coder.workflow_steps.notices"
_REBASE = "mcp_coder.workflow_steps.rebase.git_only"
_PROJECT = Path("/test")
_BRANCH = "feat"
_PROVIDER = "claude"
_ISSUE = 123
_CI_STATUS: dict[str, Any] = {"run": {"status": "completed"}, "jobs": []}


def _run(
    *,
    issue: int | None = _ISSUE,
    labels: bool = True,
    post: bool = False,
    auto_merge: bool = False,
    mcp_config: str | None = None,
    settings_file: str | None = None,
) -> RunContext:
    """A phase B run context for ``_PROJECT``."""
    return RunContext(
        project_dir=_PROJECT,
        issue_number=issue,
        provider=_PROVIDER,
        mcp_config=mcp_config,
        settings_file=settings_file,
        update_issue_labels=labels,
        post_issue_comments=post,
        start_time=0.0,
        definition=PHASE_B,
        auto_merge=auto_merge,
    )


@dataclass
class _Mocks:
    poll: MagicMock
    rebase: MagicMock
    ci_manager_cls: MagicMock
    ci_poll: MagicMock
    sha: MagicMock
    refresh: MagicMock
    apply_label: MagicMock
    order: MagicMock


@pytest.fixture
def mocks() -> Iterator[_Mocks]:
    """Patch the collaborators of the phase B steps.

    One ``sha`` mock serves every HEAD read, in call order: the script's read
    before the checks, the CI wait's read and the refresh's read afterwards.
    """
    order = MagicMock()
    sha = MagicMock(return_value="abc123")
    with (
        patch(f"{_MODULE}.get_current_branch_name", return_value=_BRANCH),
        patch(f"{_MODULE}.apply_final_label", return_value=0) as apply_label,
        patch(f"{_MODULE}.poll_mergeable_state", return_value="clean") as poll,
        patch(
            f"{_MODULE}.rebase_and_push_or_reset",
            return_value=RebaseOutcome(reason="ok", base_branch="main"),
        ) as rebase,
        patch(f"{_MODULE}.CIResultsManager") as ci_manager_cls,
        patch(
            f"{_MODULE}._poll_for_ci_completion", return_value=(_CI_STATUS, True)
        ) as ci_poll,
        patch(f"{_MODULE}.get_latest_commit_sha", sha),
        patch(f"{_BRANCH_STEPS}.get_latest_commit_sha", sha),
        patch(f"{_BRANCH_STEPS}.refresh_pr_description", return_value=True) as refresh,
    ):
        order.attach_mock(rebase, "rebase")
        order.attach_mock(sha, "sha")
        order.attach_mock(ci_poll, "ci_poll")
        order.attach_mock(refresh, "refresh")
        yield _Mocks(
            poll=poll,
            rebase=rebase,
            ci_manager_cls=ci_manager_cls,
            ci_poll=ci_poll,
            sha=sha,
            refresh=refresh,
            apply_label=apply_label,
            order=order,
        )


def _assert_rebased_once(mocks: _Mocks) -> None:
    """Assert one git-only rebase with the post-creation outcome line."""
    mocks.rebase.assert_called_once_with(
        _PROJECT,
        _BRANCH,
        "After PR creation: ",
        suffix="; continuing without rebase",
    )


def _check(**flags: Any) -> str:
    """Run ``check_mergeability_and_ci``; return its label."""
    label, _sha = check_mergeability_and_ci(_run(**flags), _BRANCH)
    return label


def _label(mocks: _Mocks, **flags: Any) -> str:
    """Run the phase B script; return the final label it wrote."""
    assert post_creation_checks(_run(**flags)) == 0
    mocks.apply_label.assert_called_once()
    label: str = mocks.apply_label.call_args.args[2]
    return label


class TestCheckMergeabilityAndCi:
    """Tests for the polling step check_mergeability_and_ci."""

    @pytest.mark.parametrize("state", ["clean", "behind", "unknown", None])
    def test_non_dirty_state_waits_for_ci(
        self, mocks: _Mocks, state: str | None
    ) -> None:
        """Any non-dirty state goes straight to the CI wait; no rebase."""
        mocks.poll.return_value = state

        assert _check() == "pr_created"

        mocks.poll.assert_called_once_with(_PROJECT, _BRANCH)
        mocks.rebase.assert_not_called()
        mocks.ci_poll.assert_called_once_with(
            mocks.ci_manager_cls.return_value,
            _BRANCH,
            expected_sha="abc123",
            log_level=OUTPUT,
        )

    def test_ci_failure_returns_failing_ci(self, mocks: _Mocks) -> None:
        """CI completed but failed → failing_ci."""
        mocks.ci_poll.return_value = (_CI_STATUS, False)

        assert _check() == "failing_ci"

    def test_ci_no_status_returns_pr_created(self, mocks: _Mocks) -> None:
        """Timeout / no CI / API error (None, True) → pr_created."""
        mocks.ci_poll.return_value = (None, True)

        assert _check() == "pr_created"

    def test_dirty_then_clean_after_rebase(self, mocks: _Mocks) -> None:
        """Dirty PR is rebased once; clean afterwards → CI wait → pr_created."""
        mocks.poll.side_effect = ["dirty", "clean"]

        assert _check() == "pr_created"

        _assert_rebased_once(mocks)
        assert mocks.poll.call_count == 2
        mocks.ci_poll.assert_called_once()

    def test_dirty_after_rebase_returns_merge_conflict(self, mocks: _Mocks) -> None:
        """Still dirty after the rebase → merge_conflict; CI not polled."""
        mocks.poll.side_effect = ["dirty", "dirty"]
        mocks.rebase.return_value = RebaseOutcome(reason="conflict", base_branch="main")

        assert _check() == "merge_conflict"

        _assert_rebased_once(mocks)
        mocks.ci_manager_cls.assert_not_called()
        mocks.ci_poll.assert_not_called()

    def test_ci_manager_error_returns_pr_created(self, mocks: _Mocks) -> None:
        """CIResultsManager construction failure → pr_created, no CI poll."""
        mocks.ci_manager_cls.side_effect = ValueError("no token")

        assert _check() == "pr_created"

        mocks.ci_poll.assert_not_called()

    def test_expected_sha_read_after_rebase(self, mocks: _Mocks) -> None:
        """expected_sha is the HEAD read after the rebase."""
        mocks.poll.side_effect = ["dirty", "clean"]
        mocks.sha.side_effect = ["rebased-sha"]

        _check()

        names = [c[0] for c in mocks.order.mock_calls]
        assert names[:2] == ["rebase", "sha"]
        assert mocks.ci_poll.call_args.kwargs["expected_sha"] == "rebased-sha"

    def test_none_sha_passed_through(self, mocks: _Mocks) -> None:
        """A None HEAD is passed to the CI wait unchanged."""
        mocks.sha.return_value = None

        assert _check() == "pr_created"

        assert mocks.ci_poll.call_args.kwargs["expected_sha"] is None

    def test_verified_sha_only_on_real_green(self, mocks: _Mocks) -> None:
        """The SHA is returned only when CI really passed on HEAD."""
        mocks.ci_poll.return_value = (
            {"run": {"status": "completed", "commit_sha": "abc123"}, "jobs": []},
            True,
        )
        assert check_mergeability_and_ci(_run(), _BRANCH) == ("pr_created", "abc123")

        mocks.ci_poll.return_value = (None, True)
        assert check_mergeability_and_ci(_run(), _BRANCH) == ("pr_created", None)


class TestPostCreationChecks:
    """The phase B script: HEAD read, checks, then the label write."""

    def test_push_failed_waits_on_pushed_sha_without_refresh(
        self, mocks: _Mocks
    ) -> None:
        """Rebase push fails → HEAD reset; CI waits on the PR's SHA; no refresh."""
        head = {"sha": "pushed-sha"}

        def attempt(_project_dir: Path) -> RebaseOutcome:
            head["sha"] = "unpushed-sha"
            return RebaseOutcome(reason="push_failed", base_branch="main")

        def reset(_project_dir: Path, sha: str) -> bool:
            head["sha"] = sha
            return True

        def read_head(_project_dir: Path) -> str:
            return head["sha"]

        mocks.poll.side_effect = ["dirty", "clean"]
        mocks.rebase.side_effect = rebase_and_push_or_reset
        mocks.sha.side_effect = read_head

        with (
            patch(f"{_REBASE}.attempt_rebase_and_push", side_effect=attempt),
            patch(f"{_REBASE}.get_latest_commit_sha", side_effect=read_head),
            patch(f"{_REBASE}._reset_hard", side_effect=reset) as mock_reset,
        ):
            assert _label(mocks) == "pr_created"

        mock_reset.assert_called_once_with(_PROJECT, "pushed-sha")
        assert mocks.ci_poll.call_args.kwargs["expected_sha"] == "pushed-sha"
        mocks.refresh.assert_not_called()

    def test_head_read_before_rebase(self, mocks: _Mocks) -> None:
        """The script reads HEAD before the checks; the CI wait reads it again."""
        mocks.poll.side_effect = ["dirty", "clean"]
        mocks.sha.side_effect = ["before-sha", "rebased-sha", "rebased-sha"]

        _label(mocks)

        names = [c[0] for c in mocks.order.mock_calls]
        assert names[:3] == ["sha", "rebase", "sha"]
        assert mocks.ci_poll.call_args.kwargs["expected_sha"] == "rebased-sha"

    def test_no_branch_skips_checks_and_sets_pr_created(
        self, mocks: _Mocks, caplog: pytest.LogCaptureFixture
    ) -> None:
        """No current branch → ERROR, no checks, final label pr_created."""
        with (
            patch(f"{_MODULE}.get_current_branch_name", return_value=None),
            caplog.at_level(logging.DEBUG),
        ):
            assert _label(mocks) == "pr_created"

        mocks.poll.assert_not_called()
        mocks.sha.assert_not_called()
        assert "Could not determine current branch; skipping PR checks" in caplog.text

    def test_step_line_logged_first(
        self, mocks: _Mocks, caplog: pytest.LogCaptureFixture
    ) -> None:
        """The post-creation checks line is the first OUTPUT line."""
        caplog.set_level(OUTPUT)

        _label(mocks)

        lines = [r.getMessage() for r in caplog.records if r.levelno == OUTPUT]
        assert lines[0] == "PR creation: post-creation checks"


class TestPostCreationRefresh:
    """Tests for the PR description refresh in the phase B script."""

    def test_head_unchanged_skips_refresh(self, mocks: _Mocks) -> None:
        """No push during phase B → no refresh."""
        assert _label(mocks) == "pr_created"

        mocks.refresh.assert_not_called()

    def test_rebase_changed_head_refreshes_after_ci(self, mocks: _Mocks) -> None:
        """Dirty rebase pushed a new HEAD → refresh after the CI wait."""
        mocks.poll.side_effect = ["dirty", "clean"]
        mocks.sha.side_effect = ["before", "after", "after"]

        label = _label(mocks, mcp_config="mcp.json", settings_file="settings.json")

        assert label == "pr_created"
        mocks.refresh.assert_called_once_with(
            _PROJECT, _BRANCH, _PROVIDER, "mcp.json", "settings.json"
        )
        names = [c[0] for c in mocks.order.mock_calls]
        assert names.index("ci_poll") < names.index("refresh")

    def test_merge_conflict_still_refreshes(self, mocks: _Mocks) -> None:
        """HEAD changed but still dirty → refresh runs, label merge_conflict."""
        mocks.poll.side_effect = ["dirty", "dirty"]
        mocks.sha.side_effect = ["before", "after"]

        assert _label(mocks) == "merge_conflict"

        mocks.refresh.assert_called_once_with(_PROJECT, _BRANCH, _PROVIDER, None, None)

    @pytest.mark.parametrize("refreshed", [True, False])
    def test_label_unchanged_by_refresh_result(
        self, mocks: _Mocks, refreshed: bool
    ) -> None:
        """The refresh result never changes the final label."""
        mocks.poll.side_effect = ["dirty", "clean"]
        mocks.sha.side_effect = ["before", "after", "after"]
        mocks.ci_poll.return_value = (_CI_STATUS, False)
        mocks.refresh.return_value = refreshed

        assert _label(mocks) == "failing_ci"

        mocks.refresh.assert_called_once()

    def test_refresh_before_label(self, mocks: _Mocks) -> None:
        """The refresh runs before the final label is written."""
        mocks.poll.side_effect = ["dirty", "clean"]
        mocks.sha.side_effect = ["before", "after", "after"]
        mocks.order.attach_mock(mocks.apply_label, "apply_label")

        _label(mocks)

        names = [c[0] for c in mocks.order.mock_calls]
        assert names.index("refresh") < names.index("apply_label")


class TestPostCreationLabel:
    """The script writes the final label and returns its exit code."""

    @pytest.mark.parametrize("rc", [0, 1])
    def test_forwards_issue_and_returns_exit_code(
        self, mocks: _Mocks, rc: int, caplog: pytest.LogCaptureFixture
    ) -> None:
        """The label moves from pr_creating on the issue; its rc is returned."""
        mocks.apply_label.return_value = rc

        with caplog.at_level(logging.DEBUG):
            result = post_creation_checks(_run())

        assert result == rc
        mocks.apply_label.assert_called_once_with(
            _PROJECT, "pr_creating", "pr_created", _ISSUE
        )
        assert ("final issue label not applied" in caplog.text) is bool(rc)
        assert ("completed successfully!" in caplog.text) is not bool(rc)


class TestFinalLabelRules:
    """Final-label rules: label write, skipped write and the exit code."""

    @pytest.fixture
    def checks(self, mocks: _Mocks) -> Iterator[MagicMock]:
        """Patch the polling step as the script sees it."""
        with patch(
            f"{_CORE}.check_mergeability_and_ci", return_value=("pr_created", None)
        ) as mock:
            yield mock

    @pytest.mark.parametrize("label", ["merge_conflict", "failing_ci", "pr_created"])
    def test_exit_code_per_label(
        self, mocks: _Mocks, checks: MagicMock, label: str
    ) -> None:
        """Every phase B label is handled: exit 0 once it is written."""
        checks.return_value = (label, None)

        assert post_creation_checks(_run()) == 0

        mocks.apply_label.assert_called_once_with(
            _PROJECT, "pr_creating", label, _ISSUE
        )

    @pytest.mark.parametrize(
        ("label", "expected"),
        [("merge_conflict", 1), ("failing_ci", 0), ("pr_created", 0)],
    )
    def test_labels_off_skips_write_keeps_exit_code(
        self,
        mocks: _Mocks,
        checks: MagicMock,
        caplog: pytest.LogCaptureFixture,
        label: str,
        expected: int,
    ) -> None:
        """update_issue_labels=False → no label write; a conflict still exits 1."""
        checks.return_value = (label, None)

        with caplog.at_level(logging.DEBUG):
            assert post_creation_checks(_run(labels=False)) == expected

        mocks.apply_label.assert_not_called()
        assert f"Post-creation outcome: {label} (label not updated)" in caplog.text
        assert "Skipping label update" not in caplog.text

    def test_merge_conflict_without_issue_returns_1(
        self, mocks: _Mocks, checks: MagicMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Labels on but no linked issue → nothing triggers fix-conflict → exit 1."""
        checks.return_value = ("merge_conflict", None)

        with caplog.at_level(logging.DEBUG):
            assert post_creation_checks(_run(issue=None)) == 1

        mocks.apply_label.assert_not_called()
        assert "fix-conflict was not triggered" in caplog.text

    def test_no_issue_skips_write_with_warning(
        self, mocks: _Mocks, checks: MagicMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Labels on but no linked issue → no write, 'completed with warnings'."""
        with caplog.at_level(logging.DEBUG):
            assert post_creation_checks(_run(issue=None)) == 0

        mocks.apply_label.assert_not_called()
        assert "Skipping label update: branch was not linked to an issue" in (
            caplog.text
        )
        assert "completed with warnings" in caplog.text

    def test_labels_off_completes_successfully(
        self, mocks: _Mocks, checks: MagicMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Labels off → 'completed successfully!', not 'with warnings'."""
        caplog.set_level(OUTPUT)

        assert post_creation_checks(_run(labels=False)) == 0

        assert "Create PR workflow completed successfully!" in caplog.text
        assert "completed with warnings" not in caplog.text


_GREEN: dict[str, Any] = {
    "run": {"status": "completed", "commit_sha": "abc123"},
    "jobs": [],
}


class TestPostCreationAutoMerge:
    """The script hands a real green on HEAD to the auto-merge step."""

    @pytest.fixture
    def merge(self, mocks: _Mocks) -> Iterator[tuple[MagicMock, MagicMock]]:
        """Patch run_auto_merge / finish_auto_merge; attach them to the order mock."""
        with (
            patch(f"{_MODULE}.run_auto_merge") as run_merge,
            patch(f"{_MODULE}.finish_auto_merge", return_value=7) as finish,
        ):
            mocks.order.attach_mock(run_merge, "run_merge")
            yield run_merge, finish

    def _run_script(self, auto_merge: bool) -> int:
        return post_creation_checks(_run(post=True, auto_merge=auto_merge))

    def test_real_green_merges_after_refresh(
        self, mocks: _Mocks, merge: tuple[MagicMock, MagicMock]
    ) -> None:
        """Real green + auto_merge → merge with verified_sha, after the refresh."""
        run_merge, finish = merge
        mocks.poll.side_effect = ["dirty", "clean"]
        mocks.sha.side_effect = ["before", "abc123", "abc123"]
        mocks.ci_poll.return_value = (_GREEN, True)

        assert self._run_script(auto_merge=True) == 7

        run_merge.assert_called_once_with(_PROJECT, _BRANCH, verified_sha="abc123")
        finish.assert_called_once_with(
            _PROJECT,
            run_merge.return_value,
            from_label_id="pr_creating",
            issue_number=_ISSUE,
            update_issue_labels=True,
            post_issue_comments=True,
        )
        names = [c[0] for c in mocks.order.mock_calls]
        assert names.index("refresh") < names.index("run_merge")
        mocks.apply_label.assert_not_called()

    def test_auto_merge_off_does_not_merge(
        self, mocks: _Mocks, merge: tuple[MagicMock, MagicMock]
    ) -> None:
        """auto_merge=False → no merge even on a real green."""
        mocks.ci_poll.return_value = (_GREEN, True)

        assert self._run_script(auto_merge=False) == 0

        merge[0].assert_not_called()
        mocks.apply_label.assert_called_once()
        assert mocks.apply_label.call_args.args[2] == "pr_created"

    @pytest.mark.parametrize(
        "ci_result",
        [
            (None, True),
            (_CI_STATUS, True),
            ({"run": {"status": "completed", "commit_sha": "other"}, "jobs": []}, True),
        ],
        ids=["soft_pass", "no_commit_sha", "sha_mismatch"],
    )
    def test_not_verified_green_keeps_pr_created(
        self,
        mocks: _Mocks,
        merge: tuple[MagicMock, MagicMock],
        caplog: pytest.LogCaptureFixture,
        ci_result: tuple[dict[str, Any] | None, bool],
    ) -> None:
        """Soft pass / mismatching commit_sha → no merge, warning, pr_created."""
        mocks.ci_poll.return_value = ci_result

        with caplog.at_level(logging.WARNING):
            assert self._run_script(auto_merge=True) == 0

        merge[0].assert_not_called()
        assert "Auto-merge skipped" in caplog.text
        assert mocks.apply_label.call_args.args[2] == "pr_created"

    def test_failing_ci_does_not_merge(
        self, mocks: _Mocks, merge: tuple[MagicMock, MagicMock]
    ) -> None:
        """failing_ci → no merge."""
        mocks.ci_poll.return_value = (_GREEN, False)

        self._run_script(auto_merge=True)

        merge[0].assert_not_called()
        assert mocks.apply_label.call_args.args[2] == "failing_ci"

    def test_merge_conflict_does_not_merge(
        self, mocks: _Mocks, merge: tuple[MagicMock, MagicMock]
    ) -> None:
        """merge_conflict → no merge."""
        mocks.poll.side_effect = ["dirty", "dirty"]

        self._run_script(auto_merge=True)

        merge[0].assert_not_called()
        assert mocks.apply_label.call_args.args[2] == "merge_conflict"


class TestCheckBranchMoved:
    """A branch_moved rebase posts a best-effort comment; labels do not change."""

    @pytest.fixture(autouse=True)
    def branch_moved(self, mocks: _Mocks) -> Iterator[None]:
        """Make the PR dirty and the rebase stop on branch_moved."""
        mocks.poll.return_value = "dirty"
        mocks.rebase.return_value = RebaseOutcome("branch_moved", "main", "abc1234")
        with patch(
            "mcp_coder.workflow_utils.failure_handling._branch_head",
            return_value=("feat", "abc1234"),
        ):
            yield

    def test_posts_comment(self) -> None:
        """Comments on, issue set → one comment; label merge_conflict."""
        with patch(f"{_NOTICES}.post_issue_comment") as mock_post:
            label = _check(post=True)

        mock_post.assert_called_once()
        project_dir, issue, body = mock_post.call_args.args
        assert (project_dir, issue) == (_PROJECT, _ISSUE)
        assert body.splitlines()[0] == "## ❌ PR Creation Failed"
        assert "**Stage:** Post-creation rebase" in body
        assert f"**Reason:** {BRANCH_MOVED_REASON}" in body
        assert f"**Next step:** {BRANCH_MOVED_NEXT_STEP}" in body
        assert label == "merge_conflict"

    @pytest.mark.parametrize(
        ("post", "issue"), [(False, _ISSUE), (True, None)], ids=["no_post", "no_issue"]
    )
    def test_no_comment_when_not_postable(self, post: bool, issue: int | None) -> None:
        """Comments off or no linked issue → no comment; same label."""
        with patch(f"{_NOTICES}.post_issue_comment") as mock_post:
            label = _check(post=post, issue=issue)

        mock_post.assert_not_called()
        assert label == "merge_conflict"

    @pytest.mark.parametrize("reason", ["push_failed", "conflict"])
    def test_other_reason_posts_no_comment(self, mocks: _Mocks, reason: str) -> None:
        """Only branch_moved comments; other reasons stay as they were."""
        mocks.rebase.return_value = RebaseOutcome(reason, "main")  # type: ignore[arg-type]

        with patch(f"{_NOTICES}.post_issue_comment") as mock_post:
            _check(post=True)

        mock_post.assert_not_called()

    def test_poll_settles_after_rebase(self, mocks: _Mocks) -> None:
        """The comment is posted even when the second poll is clean."""
        mocks.poll.side_effect = ["dirty", "clean"]

        with patch(f"{_NOTICES}.post_issue_comment") as mock_post:
            label = _check(post=True)

        mock_post.assert_called_once()
        assert label == "pr_created"

    def test_failed_post_changes_nothing(self, mocks: _Mocks) -> None:
        """A comment that cannot be posted leaves the label and exit code alone."""
        with patch(
            "mcp_coder.workflow_utils.failure_handling.IssueManager",
            side_effect=RuntimeError("boom"),
        ) as mock_manager:
            result = post_creation_checks(_run(post=True))

        mock_manager.assert_called_once_with(_PROJECT)
        assert result == 0
        assert mocks.apply_label.call_args.args[2] == "merge_conflict"
