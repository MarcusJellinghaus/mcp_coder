"""Tests for the gh-tool merge-pr CLI command."""

import argparse
import logging
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from requests.exceptions import RetryError

from mcp_coder.cli.commands.merge_pr import execute_merge_pr
from mcp_coder.mcp_workspace_github import GithubException
from mcp_coder.workflow_steps.merge_alerts import AlertGateResult
from mcp_coder.workflow_steps.merge_check import AttemptKind, MergeAttempt

_MODULE = "mcp_coder.cli.commands.merge_pr"
_CHECK_MODULE = "mcp_coder.workflow_steps.merge_check"
_PROJECT = Path("/test/project")
_URL = "https://github.com/o/r"
_SHA = "a" * 40
_OTHER_SHA = "b" * 40

ALL_TOKENS = (
    "no-pr",
    "several-prs",
    "draft",
    "threads",
    "changes-requested",
    "review-read-failed",
    "ci-failed",
    "ci-not-green",
    "alerts",
    "alerts-unavailable",
    "dirty",
    "behind",
    "not-mergeable:<state>",
    "head-moved",
    "merge-refused:<status>",
)


def _pr(
    head_branch: str = "123-feature",
    head_sha: str | None = _SHA,
    draft: bool = False,
    number: int = 7,
) -> dict[str, Any]:
    return {
        "number": number,
        "title": "Add feature",
        "head_branch": head_branch,
        "head_sha": head_sha,
        "base_branch": "main",
        "draft": draft,
        "mergeable_state": "clean",
    }


def _feedback(
    threads: list[dict[str, Any]] | None = None,
    changes_requested: list[dict[str, Any]] | None = None,
    unavailable: dict[str, Exception] | None = None,
) -> dict[str, Any]:
    return {
        "unresolved_threads": threads or [],
        "resolved_thread_count": 0,
        "commented_reviews": [],
        "changes_requested": changes_requested or [],
        "conversation_comments": [],
        "alerts": [],
        "unavailable": unavailable or {},
        "skipped": {},
    }


def _remote(*branches: str, success: bool = True) -> dict[str, Any]:
    return {
        "success": success,
        "error": None if success else "git ls-remote failed (exit 1)",
        "returncode": 0 if success else 1,
        "stderr": "" if success else "fatal: no remote",
        "branches": list(branches),
    }


def _merge_result(
    outcome: str = "merged", status: int | None = 200, message: str = "merged"
) -> dict[str, Any]:
    return {
        "merged": outcome == "merged",
        "outcome": outcome,
        "sha": None,
        "message": message,
        "status": status,
    }


def _attempt(
    kind: AttemptKind = "merged",
    outcome: str = "merged",
    status: int | None = 200,
    message: str = "merged",
) -> MergeAttempt:
    return MergeAttempt(kind, _merge_result(outcome, status, message))  # type: ignore[arg-type]


def _github_error(status: int) -> GithubException:
    return GithubException(status, {"message": "nope"}, None)


THREAD = {"path": "a.py", "line": 1, "author": "rev", "body": "fix"}
CHANGES = {"author": "rev", "body": "no", "submitted_at": None}


@dataclass
class Mocks:
    """Patched collaborators of merge-pr."""

    resolve: MagicMock
    resolve_repo: MagicMock
    remote: MagicMock
    pr_cls: MagicMock
    pr_manager: MagicMock
    check_ci: MagicMock
    gate: MagicMock
    poll: MagicMock
    head_sha: MagicMock
    merge: MagicMock


@pytest.fixture(name="mocks")
def _mocks() -> Iterator[Mocks]:
    pr_manager = MagicMock()
    pr_manager.find_pull_request_by_head.side_effect = lambda branch: [
        _pr(head_branch=branch)
    ]
    pr_manager.get_pr_feedback.return_value = _feedback()
    pr_manager.list_pull_requests.return_value = [
        _pr(head_branch="123-feature"),
        _pr(head_branch="main", number=1),
    ]
    with (
        patch(f"{_MODULE}.resolve_project_dir", return_value=_PROJECT) as resolve,
        patch(f"{_MODULE}.resolve_repo_url", return_value=_URL) as resolve_repo,
        patch(
            f"{_MODULE}.list_remote_branches",
            return_value=_remote("123-feature", "main"),
        ) as remote,
        patch(f"{_MODULE}.PullRequestManager", return_value=pr_manager) as pr_cls,
        patch(f"{_CHECK_MODULE}.check_ci_on_sha", return_value="green") as check_ci,
        patch(
            f"{_CHECK_MODULE}.run_alert_gate",
            return_value=AlertGateResult("clear", feedback=_feedback()),  # type: ignore[arg-type]
        ) as gate,
        patch(f"{_CHECK_MODULE}.poll_mergeable_state", return_value="clean") as poll,
        patch(f"{_CHECK_MODULE}.pr_head_sha", return_value=_SHA) as head_sha,
        patch(f"{_MODULE}.squash_merge", return_value=_attempt()) as merge,
    ):
        yield Mocks(
            resolve=resolve,
            resolve_repo=resolve_repo,
            remote=remote,
            pr_cls=pr_cls,
            pr_manager=pr_manager,
            check_ci=check_ci,
            gate=gate,
            poll=poll,
            head_sha=head_sha,
            merge=merge,
        )


def _args() -> argparse.Namespace:
    return argparse.Namespace(issue_number=123, project_dir=None, repo=None)


def _run(capsys: pytest.CaptureFixture[str]) -> tuple[int, str]:
    rc = execute_merge_pr(_args())
    return rc, capsys.readouterr().out


class TestHappyPath:
    """A PR with nothing blocking it is merged."""

    def test_merges(self, mocks: Mocks, capsys: pytest.CaptureFixture[str]) -> None:
        rc, out = _run(capsys)

        assert rc == 0
        assert out == "merged PR #7 for issue #123 into main\n"
        mocks.resolve.assert_called_once_with(None)
        mocks.remote.assert_called_once_with(_PROJECT)
        mocks.pr_manager.find_pull_request_by_head.assert_called_once_with(
            "123-feature"
        )
        mocks.check_ci.assert_called_once_with(_PROJECT, "123-feature", _SHA)
        mocks.gate.assert_called_once_with(_PROJECT, 7, _SHA)
        mocks.poll.assert_called_once_with(_PROJECT, "123-feature")
        mocks.head_sha.assert_called_once_with(_PROJECT, "123-feature")
        mocks.merge.assert_called_once()
        project_dir, pr, sha = mocks.merge.call_args.args
        assert project_dir == _PROJECT
        assert pr["number"] == 7
        assert sha == _SHA

    def test_early_feedback_read_has_no_include_alerts(self, mocks: Mocks) -> None:
        execute_merge_pr(_args())

        mocks.pr_manager.get_pr_feedback.assert_called_once_with(7)


# --- mutations: each sets up one refusal --------------------------------------


def _no_matching_branch(m: Mocks) -> None:
    m.remote.return_value = _remote("456-other", "main")


def _pr_without_head_sha(m: Mocks) -> None:
    m.pr_manager.find_pull_request_by_head.side_effect = None
    m.pr_manager.find_pull_request_by_head.return_value = [_pr(head_sha=None)]


def _two_branches(m: Mocks) -> None:
    m.remote.return_value = _remote("123-feature", "fix/123_other")


def _draft(m: Mocks) -> None:
    m.pr_manager.find_pull_request_by_head.side_effect = None
    m.pr_manager.find_pull_request_by_head.return_value = [_pr(draft=True)]


def _threads(m: Mocks) -> None:
    m.pr_manager.get_pr_feedback.return_value = _feedback(threads=[THREAD])


def _changes_requested(m: Mocks) -> None:
    m.pr_manager.get_pr_feedback.return_value = _feedback(changes_requested=[CHANGES])


def _review_read_failed(m: Mocks) -> None:
    m.pr_manager.get_pr_feedback.return_value = _feedback(
        unavailable={"threads": _github_error(500)}
    )


def _ci(verdict: str) -> Callable[[Mocks], None]:
    def mutate(m: Mocks) -> None:
        m.check_ci.return_value = verdict

    return mutate


def _gate(result: AlertGateResult) -> Callable[[Mocks], None]:
    def mutate(m: Mocks) -> None:
        m.gate.return_value = result

    return mutate


def _state(state: str | None) -> Callable[[Mocks], None]:
    def mutate(m: Mocks) -> None:
        m.poll.return_value = state

    return mutate


def _second_read(**kwargs: Any) -> Callable[[Mocks], None]:
    def mutate(m: Mocks) -> None:
        m.gate.return_value = AlertGateResult(
            "clear",
            feedback=_feedback(**kwargs),  # type: ignore[arg-type]
        )

    return mutate


_second_read_threads = _second_read(threads=[THREAD])


def _second_read_threads_head_moved(m: Mocks) -> None:
    _second_read_threads(m)
    m.head_sha.return_value = _OTHER_SHA


def _head_moved(m: Mocks) -> None:
    m.head_sha.return_value = _OTHER_SHA


def _merge(
    kind: AttemptKind, outcome: str, status: int | None
) -> Callable[[Mocks], None]:
    def mutate(m: Mocks) -> None:
        m.merge.return_value = _attempt(kind, outcome, status, message="refused")

    return mutate


@pytest.mark.parametrize(
    ("mutate", "expected", "merge_called"),
    [
        pytest.param(_no_matching_branch, "no-pr", False, id="no-pr"),
        pytest.param(_pr_without_head_sha, "no-pr", False, id="no-pr-no-head-sha"),
        pytest.param(_two_branches, "several-prs", False, id="several-prs"),
        pytest.param(_draft, "draft", False, id="draft"),
        pytest.param(_threads, "threads", False, id="threads"),
        pytest.param(
            _changes_requested, "changes-requested", False, id="changes-requested"
        ),
        pytest.param(
            _review_read_failed, "review-read-failed", False, id="review-read-failed"
        ),
        pytest.param(_ci("failed"), "ci-failed", False, id="ci-failed"),
        pytest.param(_ci("soft"), "ci-not-green", False, id="ci-not-green"),
        pytest.param(
            _gate(AlertGateResult("alerts", feedback=_feedback())),  # type: ignore[arg-type]
            "alerts",
            False,
            id="alerts",
        ),
        pytest.param(
            _gate(AlertGateResult("check_failed", "lookup failed")),
            "alerts-unavailable",
            False,
            id="alerts-unavailable",
        ),
        pytest.param(_state("dirty"), "dirty", False, id="dirty"),
        pytest.param(_state("behind"), "behind", False, id="behind"),
        pytest.param(
            _state("blocked"), "not-mergeable:blocked", False, id="not-mergeable"
        ),
        pytest.param(
            _state(None), "not-mergeable:unknown", False, id="not-mergeable-unknown"
        ),
        pytest.param(_second_read_threads, "threads", False, id="second-read-threads"),
        pytest.param(
            _second_read(changes_requested=[CHANGES]),
            "changes-requested",
            False,
            id="second-read-changes-requested",
        ),
        pytest.param(
            _second_read(unavailable={"threads": _github_error(500)}),
            "review-read-failed",
            False,
            id="second-read-review-read-failed",
        ),
        pytest.param(
            _second_read_threads_head_moved,
            "threads",
            False,
            id="second-read-threads-head-moved",
        ),
        pytest.param(_head_moved, "head-moved", False, id="head-moved-recheck"),
        pytest.param(
            _merge("pr_changed", "refused", 409),
            "head-moved",
            True,
            id="head-moved-409",
        ),
        pytest.param(
            _merge("refused", "refused", 405),
            "merge-refused:405",
            True,
            id="merge-refused-405",
        ),
        pytest.param(
            _merge("error", "error", None),
            "merge-refused:error",
            True,
            id="merge-refused-err",
        ),
    ],
)
def test_refusal(
    mocks: Mocks,
    capsys: pytest.CaptureFixture[str],
    mutate: Callable[[Mocks], None],
    expected: str,
    merge_called: bool,
) -> None:
    """Each showstopper prints its token and exits 1."""
    mutate(mocks)

    rc, out = _run(capsys)

    assert rc == 1
    assert out == f"refused: {expected}\n"
    assert mocks.merge.called is merge_called


def _resolve_fails(m: Mocks) -> None:
    m.resolve.side_effect = ValueError("bad project dir")


def _no_token(m: Mocks) -> None:
    m.pr_cls.side_effect = ValueError("no GitHub token")


def _listing_fails(m: Mocks) -> None:
    m.remote.return_value = _remote(success=False)


def _auth_error(m: Mocks) -> None:
    m.pr_manager.find_pull_request_by_head.side_effect = _github_error(401)


def _rate_limit_in(section: str) -> Callable[[Mocks], None]:
    def mutate(m: Mocks) -> None:
        m.pr_manager.get_pr_feedback.return_value = _feedback(
            unavailable={section: RetryError("retries exhausted")}
        )

    return mutate


def _gate_rate_limited(m: Mocks) -> None:
    m.gate.return_value = AlertGateResult("rate_limited", feedback=_feedback())  # type: ignore[arg-type]


def _gate_raises(m: Mocks) -> None:
    m.gate.side_effect = _github_error(429)


@pytest.mark.parametrize(
    "mutate",
    [
        pytest.param(_resolve_fails, id="bad-project-dir"),
        pytest.param(_no_token, id="no-token"),
        pytest.param(_listing_fails, id="listing-fails"),
        pytest.param(_auth_error, id="auth-401"),
        pytest.param(_rate_limit_in("threads"), id="rate-limit-threads"),
        pytest.param(_rate_limit_in("comments"), id="rate-limit-comments"),
        pytest.param(
            _second_read(unavailable={"threads": RetryError("retries exhausted")}),
            id="second-read-rate-limit-threads",
        ),
        pytest.param(
            _second_read(unavailable={"comments": RetryError("retries exhausted")}),
            id="second-read-rate-limit-comments",
        ),
        pytest.param(_gate_rate_limited, id="gate-rate-limited"),
        pytest.param(_gate_raises, id="gate-raises"),
        pytest.param(_merge("rate_limited", "error", 429), id="merge-429"),
    ],
)
def test_error(
    mocks: Mocks,
    capsys: pytest.CaptureFixture[str],
    mutate: Callable[[Mocks], None],
) -> None:
    """Errors exit 2 with nothing on stdout."""
    mutate(mocks)

    rc, out = _run(capsys)

    assert rc == 2
    assert out == ""


class TestOrder:
    """Later checks are skipped once an earlier one refuses."""

    def test_draft_skips_ci(self, mocks: Mocks) -> None:
        _draft(mocks)

        execute_merge_pr(_args())

        mocks.check_ci.assert_not_called()
        mocks.pr_manager.get_pr_feedback.assert_not_called()

    def test_ci_failed_skips_gate(self, mocks: Mocks) -> None:
        _ci("failed")(mocks)

        execute_merge_pr(_args())

        mocks.gate.assert_not_called()

    def test_dirty_wins_over_threads_in_gate_feedback(
        self, mocks: Mocks, capsys: pytest.CaptureFixture[str]
    ) -> None:
        mocks.gate.return_value = AlertGateResult(
            "clear",
            feedback=_feedback(threads=[THREAD]),  # type: ignore[arg-type]
        )
        mocks.poll.return_value = "dirty"

        rc, out = _run(capsys)

        assert rc == 1
        assert out == "refused: dirty\n"
        mocks.merge.assert_not_called()

    def test_alerts_unavailable_logs_detail(
        self, mocks: Mocks, caplog: pytest.LogCaptureFixture
    ) -> None:
        _gate(AlertGateResult("check_failed", "lookup failed"))(mocks)

        with caplog.at_level(logging.WARNING):
            execute_merge_pr(_args())

        assert any("lookup failed" in message for message in caplog.messages)


@pytest.mark.parametrize(
    ("branch", "expected_rc"),
    [
        pytest.param("feature/123_x", 0, id="prefix-underscore"),
        pytest.param("1234-x", 1, id="longer-number"),
        pytest.param("x123-y", 1, id="number-inside-word"),
    ],
)
def test_branch_pattern(mocks: Mocks, branch: str, expected_rc: int) -> None:
    """Only branches named ``N-…`` or ``…/N_…`` belong to issue N."""
    mocks.remote.return_value = _remote(branch)

    assert execute_merge_pr(_args()) == expected_rc


def _repo_args(repo: str = "o/r", project_dir: str | None = None) -> argparse.Namespace:
    return argparse.Namespace(issue_number=123, project_dir=project_dir, repo=repo)


def _run_repo(
    capsys: pytest.CaptureFixture[str], args: argparse.Namespace | None = None
) -> tuple[int, str]:
    rc = execute_merge_pr(args or _repo_args())
    return rc, capsys.readouterr().out


class TestRepo:
    """``--repo`` merges through the API, without a local checkout."""

    def test_merges_without_checkout(
        self, mocks: Mocks, capsys: pytest.CaptureFixture[str]
    ) -> None:
        rc, out = _run_repo(capsys)

        assert rc == 0
        assert out == "merged PR #7 for issue #123 into main\n"
        mocks.resolve.assert_not_called()
        mocks.remote.assert_not_called()
        mocks.resolve_repo.assert_called_once_with("o/r")
        assert mocks.pr_cls.call_args_list
        for call in mocks.pr_cls.call_args_list:
            assert call.kwargs == {"repo_url": _URL}
            assert not call.args
        mocks.pr_manager.list_pull_requests.assert_called_once_with(state="open")
        mocks.pr_manager.find_pull_request_by_head.assert_called_once_with(
            "123-feature"
        )
        mocks.check_ci.assert_called_once_with(_URL, "123-feature", _SHA)
        mocks.gate.assert_called_once_with(_URL, 7, _SHA)
        mocks.poll.assert_called_once_with(_URL, "123-feature")
        mocks.head_sha.assert_called_once_with(_URL, "123-feature")
        target, pr, sha = mocks.merge.call_args.args
        assert target == _URL
        assert pr["number"] == 7
        assert sha == _SHA

    def test_no_open_pr_refuses_no_pr(
        self, mocks: Mocks, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # list_pull_requests returns [] on any GitHub error, auth and rate limit too.
        mocks.pr_manager.list_pull_requests.return_value = []

        rc, out = _run_repo(capsys)

        assert rc == 1
        assert out == "refused: no-pr\n"
        mocks.pr_manager.find_pull_request_by_head.assert_not_called()

    def test_fork_pr_refuses_no_pr(
        self, mocks: Mocks, capsys: pytest.CaptureFixture[str]
    ) -> None:
        mocks.pr_manager.find_pull_request_by_head.side_effect = None
        mocks.pr_manager.find_pull_request_by_head.return_value = []

        rc, out = _run_repo(capsys)

        assert rc == 1
        assert out == "refused: no-pr\n"

    def test_two_branches_refuse_several_prs(
        self, mocks: Mocks, capsys: pytest.CaptureFixture[str]
    ) -> None:
        mocks.pr_manager.list_pull_requests.return_value = [
            _pr(head_branch="123-a", number=7),
            _pr(head_branch="fix/123_b", number=8),
        ]

        rc, out = _run_repo(capsys)

        assert rc == 1
        assert out == "refused: several-prs\n"

    def test_duplicate_head_branch_looked_up_once(
        self, mocks: Mocks, capsys: pytest.CaptureFixture[str]
    ) -> None:
        mocks.pr_manager.list_pull_requests.return_value = [
            _pr(head_branch="123-feature", number=7),
            _pr(head_branch="123-feature", number=9),
        ]

        rc, _ = _run_repo(capsys)

        assert rc == 0
        mocks.pr_manager.find_pull_request_by_head.assert_called_once_with(
            "123-feature"
        )

    def test_unknown_repo_exits_2(
        self,
        mocks: Mocks,
        capsys: pytest.CaptureFixture[str],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        message = "No coordinator section matches --repo 'x' (configured sections: a)"
        mocks.resolve_repo.side_effect = ValueError(message)

        with caplog.at_level(logging.ERROR):
            rc, out = _run_repo(capsys, _repo_args(repo="x"))

        assert rc == 2
        assert out == ""
        errors = [r for r in caplog.records if r.levelno == logging.ERROR]
        assert errors[-1].getMessage() == message

    def test_repo_with_project_dir_exits_2(
        self, mocks: Mocks, capsys: pytest.CaptureFixture[str]
    ) -> None:
        rc, out = _run_repo(capsys, _repo_args(repo="o/r", project_dir="/p"))

        assert rc == 2
        assert out == ""
        mocks.resolve.assert_not_called()
        mocks.resolve_repo.assert_not_called()


class TestGhToolMergePrIntegration:
    """gh-tool merge-pr CLI integration."""

    @staticmethod
    def _merge_pr_parser() -> argparse.ArgumentParser:
        from mcp_coder.cli.main import create_parser

        parser = create_parser()
        subparsers = [
            action
            for action in parser._actions
            if isinstance(action, argparse._SubParsersAction)
        ][0]
        gh_tool_parser = subparsers.choices["gh-tool"]
        gh_tool_subparsers = [
            action
            for action in gh_tool_parser._actions
            if isinstance(action, argparse._SubParsersAction)
        ][0]
        merge_pr_parser: argparse.ArgumentParser = gh_tool_subparsers.choices[
            "merge-pr"
        ]
        return merge_pr_parser

    def test_command_exists(self) -> None:
        from mcp_coder.cli.main import create_parser

        args = create_parser().parse_args(["gh-tool", "merge-pr", "123"])

        assert args.command == "gh-tool"
        assert args.gh_tool_subcommand == "merge-pr"
        assert args.issue_number == 123
        assert args.project_dir is None
        assert args.repo is None

    def test_repo(self) -> None:
        from mcp_coder.cli.main import create_parser

        args = create_parser().parse_args(
            ["gh-tool", "merge-pr", "5", "--repo", "mcp_coder"]
        )

        assert args.issue_number == 5
        assert args.repo == "mcp_coder"

    def test_project_dir(self) -> None:
        from mcp_coder.cli.main import create_parser

        args = create_parser().parse_args(
            ["gh-tool", "merge-pr", "456", "--project-dir", "/my/project"]
        )

        assert args.issue_number == 456
        assert args.project_dir == "/my/project"

    def test_epilog_documents_contract(self) -> None:
        epilog = self._merge_pr_parser().epilog

        assert epilog is not None
        for text in ("Exit codes:", "0  Merged", "1  Refused", "2  Error"):
            assert text in epilog
        assert "Refusal tokens:" in epilog
        for token in ALL_TOKENS:
            assert token in epilog, f"token missing from epilog: {token}"

    def test_main_dispatches(self, mocks: Mocks) -> None:
        from mcp_coder.cli.pipeline import run_command
        from mcp_coder.cli.registry import ENTRIES

        args = argparse.Namespace(
            command="gh-tool",
            gh_tool_subcommand="merge-pr",
            help=False,
            log_level=None,
            issue_number=123,
            project_dir=None,
            repo=None,
        )

        with (
            patch("mcp_coder.cli.pipeline.setup_logging"),
            patch("mcp_coder.utils.ssl_setup.ensure_truststore"),
        ):
            assert run_command(ENTRIES["gh-tool merge-pr"], args) == 0
        mocks.merge.assert_called_once()
