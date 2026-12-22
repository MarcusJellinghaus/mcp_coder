"""Tests for hub.core.actions.merge: the checkout-free merge chain of both actions."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, cast
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.hub.core.actions import merge as merge_action
from mcp_coder.mcp_workspace_github import (
    GithubException,
    GitHubRateLimitError,
    MergeResult,
)
from mcp_coder.workflow_steps.merge import MergeOutcome
from mcp_coder.workflow_steps.merge_check import MergeAttempt, MergeCheck

_ACTION = merge_action.__name__
_CHECK = "mcp_coder.workflow_steps.merge_check"
_ALERTS = "mcp_coder.workflow_steps.merge_alerts"
_BOT = "mcp_coder.workflow_steps.merge"
URL = "https://github.com/o/r"
BRANCH = "123-feature"
SHA = "a" * 40
NEW_SHA = "b" * 40
RESET = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
THREAD = {"path": "a.py", "line": 1, "author": "rev", "body": "fix"}
CHANGES = {"author": "rev", "body": "no", "submitted_at": None}


def _pr(head_sha: str | None = SHA) -> dict[str, Any]:
    return {"number": 7, "title": "Add feature", "head_sha": head_sha}


def _merge(outcome: str, status: int | None, message: str = "msg") -> MergeResult:
    return cast(
        MergeResult,
        {
            "merged": outcome == "merged",
            "outcome": outcome,
            "sha": None,
            "message": message,
            "status": status,
        },
    )


def _feedback(alerts: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "unresolved_threads": [],
        "resolved_thread_count": 0,
        "commented_reviews": [],
        "changes_requested": [],
        "conversation_comments": [],
        "alerts": alerts or [],
        "unavailable": {},
        "skipped": {},
    }


def _github_error(status: int) -> GithubException:
    return GithubException(status, {"message": "nope"}, None)


# ------------------------------------------------ real check and attempt


@dataclass
class GitHub:
    """Patched GitHub managers below the shared check and attempt."""

    pr_manager: MagicMock
    pr_manager_cls: MagicMock
    poll_state: MagicMock
    local_only: dict[str, MagicMock]

    def assert_no_local_calls(self) -> None:
        """Assert no function that needs a checkout was called."""
        for name, mock in self.local_only.items():
            assert not mock.called, f"{name} was called by the hub"


@pytest.fixture(name="github")
def fixture_github() -> Iterator[GitHub]:
    """GitHub managers patched for the real check_merge and squash_merge."""
    pr_manager = MagicMock()
    pr_manager.find_pull_request_by_head.return_value = [_pr()]
    pr_manager.merge_pull_request.return_value = _merge("merged", 200)
    pr_manager.get_pr_feedback.return_value = _feedback()
    bot_local = {
        name: MagicMock(name=name)
        for name in ("get_latest_commit_sha", "rebase_and_push_or_reset")
    }
    check_local = {"_poll_for_ci_completion": MagicMock(name="_poll_for_ci_completion")}
    with (
        patch(f"{_CHECK}.PullRequestManager", return_value=pr_manager) as cls,
        patch(f"{_ALERTS}.PullRequestManager", cls),
        patch(f"{_ALERTS}.CIResultsManager"),
        patch(f"{_ACTION}.poll_mergeable_state", return_value="blocked") as poll,
        patch(f"{_CHECK}.poll_mergeable_state") as check_poll,
        patch(f"{_ALERTS}._wait_for_code_scanning", return_value=None),
        patch(f"{_ALERTS}.time.sleep"),
        patch.multiple(_BOT, **bot_local),
        patch.multiple(_CHECK, **check_local),
    ):
        yield GitHub(
            pr_manager,
            cls,
            poll,
            bot_local | check_local | {"merge_check.poll_mergeable_state": check_poll},
        )


def _run() -> merge_action._HubMerge:
    return merge_action._merge_chain(URL, BRANCH, SHA)


class TestMergeChainOnGitHub:
    """The chain on the real check and attempt never touches a checkout."""

    def test_managers_get_repo_url(self, github: GitHub) -> None:
        _run()

        assert github.pr_manager_cls.call_args_list
        for call in github.pr_manager_cls.call_args_list:
            assert call.args == ()
            assert call.kwargs == {"repo_url": URL}
        github.assert_no_local_calls()

    def test_green_path_merges(self, github: GitHub) -> None:
        merge = _run()

        assert merge.reason is None
        assert merge_action._label_outcome(merge) == MergeOutcome("merged")
        github.pr_manager.merge_pull_request.assert_called_once_with(
            7, "squash", sha=SHA, commit_title="Add feature (#7)"
        )
        github.assert_no_local_calls()

    def test_head_moved_after_the_gate_is_pr_changed(self, github: GitHub) -> None:
        github.pr_manager.find_pull_request_by_head.side_effect = [
            [_pr()],
            [_pr(NEW_SHA)],
        ]

        merge = _run()

        assert merge.reason == "pr_changed"
        assert merge_action._message(merge) == "PR changed — not merged"
        assert merge_action._label_outcome(merge) is None
        github.pr_manager.merge_pull_request.assert_not_called()
        github.assert_no_local_calls()

    def test_409_is_pr_changed_without_poll(self, github: GitHub) -> None:
        github.pr_manager.merge_pull_request.return_value = _merge("refused", 409)

        merge = _run()

        assert merge.reason == "pr_changed"
        assert merge.fields == ()
        assert merge_action._label_outcome(merge) is None
        github.poll_state.assert_not_called()
        github.assert_no_local_calls()

    def test_429_result_is_rate_limited_reset_unknown(self, github: GitHub) -> None:
        github.pr_manager.merge_pull_request.return_value = _merge("error", 429)

        merge = _run()

        assert merge.reason == "rate_limited"
        assert (
            merge_action._message(merge)
            == "GitHub rate limit, reset unknown — not merged"
        )
        github.assert_no_local_calls()

    def test_rate_limit_exception_carries_reset(self, github: GitHub) -> None:
        github.pr_manager.merge_pull_request.side_effect = GitHubRateLimitError(
            "x", reset_at=RESET
        )

        merge = _run()

        assert merge.reason == "rate_limited"
        assert merge.rate_limit_reset == RESET
        assert (
            merge_action._message(merge)
            == "GitHub rate limit, resets at 03:04 UTC — not merged"
        )
        github.assert_no_local_calls()

    @pytest.mark.parametrize(
        ("state", "message"),
        [
            ("dirty", "PR has merge conflicts — not merged"),
            ("behind", "PR is behind its base — not merged"),
        ],
    )
    def test_dirty_or_behind_after_a_refusal(
        self, github: GitHub, state: str, message: str
    ) -> None:
        github.pr_manager.merge_pull_request.return_value = _merge("refused", 405)
        github.poll_state.return_value = state

        merge = _run()

        assert merge.reason == state
        assert merge_action._message(merge) == message
        assert merge_action._label_outcome(merge) is None
        github.poll_state.assert_called_once_with(URL, BRANCH)
        github.pr_manager.merge_pull_request.assert_called_once()
        github.assert_no_local_calls()

    def test_405_clean_is_merge_failed_with_branch_and_pr(self, github: GitHub) -> None:
        github.pr_manager.merge_pull_request.return_value = _merge("refused", 405)
        github.poll_state.return_value = "clean"

        merge = _run()

        outcome = merge_action._label_outcome(merge)
        assert outcome is not None
        assert outcome.label_id == "merge_failed"
        fields = dict(outcome.comment_fields)
        assert fields["Branch"] == f"{BRANCH} @ {SHA[:7]}"
        assert fields["PR"] == "#7"
        assert fields["Mergeable state"] == "clean"
        github.assert_no_local_calls()

    def test_401_from_the_merge_is_merge_failed_with_branch_and_pr(
        self, github: GitHub
    ) -> None:
        github.pr_manager.merge_pull_request.side_effect = _github_error(401)

        merge = _run()

        assert merge.reason == "merge_failed"
        fields = dict(merge.fields)
        assert fields["Stage"] == "Auto-merge"
        assert fields["Branch"] == f"{BRANCH} @ {SHA[:7]}"
        assert fields["PR"] == "#7"
        github.assert_no_local_calls()

    def test_alert_check_failed_writes_nothing(self, github: GitHub) -> None:
        with patch(
            f"{_ALERTS}._wait_for_code_scanning", return_value="code-scanning failed"
        ):
            merge = _run()

        assert merge.reason == "alert_check_failed"
        assert (
            merge_action._message(merge)
            == "code-scanning alert check failed — not merged"
        )
        assert merge.fields == ()
        assert merge_action._label_outcome(merge) is None
        github.pr_manager.merge_pull_request.assert_not_called()
        github.assert_no_local_calls()

    def test_open_alerts_write_nothing(self, github: GitHub) -> None:
        github.pr_manager.get_pr_feedback.return_value = _feedback(
            alerts=[{"number": 1}]
        )

        merge = _run()

        assert merge.reason == "alerts_open"
        assert merge_action._message(merge) == "open code-scanning alert — not merged"
        assert merge_action._label_outcome(merge) is None
        github.pr_manager.merge_pull_request.assert_not_called()
        github.assert_no_local_calls()

    @pytest.mark.parametrize(
        ("feedback", "reason", "message"),
        [
            pytest.param(
                {"unresolved_threads": [THREAD]},
                "threads",
                "open review threads — not merged",
                id="threads",
            ),
            pytest.param(
                {"changes_requested": [CHANGES]},
                "changes_requested",
                "changes requested — not merged",
                id="changes-requested",
            ),
            pytest.param(
                {"unavailable": {"threads": _github_error(500)}},
                "review_read_failed",
                "review state could not be read: ",
                id="review-read-failed",
            ),
        ],
    )
    def test_review_state_writes_nothing(
        self, github: GitHub, feedback: dict[str, Any], reason: str, message: str
    ) -> None:
        github.pr_manager.get_pr_feedback.return_value = {**_feedback(), **feedback}

        merge = _run()

        assert merge.reason == reason
        assert merge_action._message(merge).startswith(message)
        assert merge_action._message(merge).endswith(" — not merged")
        assert merge.fields == ()
        assert merge_action._label_outcome(merge) is None
        github.pr_manager.merge_pull_request.assert_not_called()
        github.assert_no_local_calls()

    def test_review_read_failed_names_the_error(self, github: GitHub) -> None:
        github.pr_manager.get_pr_feedback.return_value = {
            **_feedback(),
            "unavailable": {"threads": _github_error(500)},
        }

        merge = _run()

        assert merge.detail is not None and "500" in merge.detail
        assert merge.detail in merge_action._message(merge)

    @pytest.mark.parametrize("section", ["threads", "comments"])
    def test_rate_limit_in_review_read(self, github: GitHub, section: str) -> None:
        github.pr_manager.get_pr_feedback.return_value = {
            **_feedback(),
            "unavailable": {section: GitHubRateLimitError("x", reset_at=RESET)},
        }

        merge = _run()

        assert merge.reason == "rate_limited"
        assert (
            merge_action._message(merge)
            == "GitHub rate limit, resets at 03:04 UTC — not merged"
        )
        assert merge_action._label_outcome(merge) is None
        github.pr_manager.merge_pull_request.assert_not_called()


# --------------------------------------------------- scripted check and attempt

REFUSED = MergeAttempt("refused", _merge("refused", 405, "HTTP 405 not mergeable"))


class _Scripted:
    """Scripted lookup, check, attempt and mergeable poll in the action module."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.pr: dict[str, Any] | Exception | None = _pr()
        self.check = MergeCheck()
        self.attempt: MergeAttempt | Exception = MergeAttempt(
            "merged", _merge("merged", 200)
        )
        self.state: str | None = "blocked"
        self.check_calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
        self.merge_calls: list[tuple[Any, ...]] = []
        monkeypatch.setattr(merge_action, "find_single_pr", self._find)
        monkeypatch.setattr(merge_action, "check_merge", self._check)
        monkeypatch.setattr(merge_action, "squash_merge", self._squash)
        monkeypatch.setattr(merge_action, "poll_mergeable_state", self._poll)

    def _find(self, *args: Any) -> dict[str, Any] | None:
        del args
        if isinstance(self.pr, Exception):
            raise self.pr
        return self.pr

    def _check(self, *args: Any, **kwargs: Any) -> MergeCheck:
        self.check_calls.append((args, kwargs))
        return self.check

    def _squash(self, *args: Any) -> MergeAttempt:
        self.merge_calls.append(args)
        if isinstance(self.attempt, Exception):
            raise self.attempt
        return self.attempt

    def _poll(self, *args: Any) -> str | None:
        del args
        return self.state


@pytest.fixture(name="scripted")
def fixture_scripted(monkeypatch: pytest.MonkeyPatch) -> _Scripted:
    """The scripted chain collaborators."""
    return _Scripted(monkeypatch)


@pytest.mark.parametrize(
    "pr",
    [
        pytest.param(_pr(NEW_SHA), id="head-differs"),
        pytest.param(None, id="no-single-pr"),
    ],
)
def test_without_the_verified_pr_the_check_is_not_called(
    scripted: _Scripted, pr: dict[str, Any] | None
) -> None:
    scripted.pr = pr

    merge = _run()

    assert merge.reason == "pr_changed"
    assert merge_action._message(merge) == "PR changed — not merged"
    assert not scripted.check_calls
    assert not scripted.merge_calls


def test_check_runs_without_ci_wait_or_mergeable_judgement(
    scripted: _Scripted,
) -> None:
    _run()

    assert scripted.check_calls == [((URL, BRANCH, 7, SHA), {})]


def test_401_from_the_lookup_has_branch_but_no_pr(scripted: _Scripted) -> None:
    scripted.pr = _github_error(401)

    merge = _run()

    assert merge.reason == "merge_failed"
    fields = dict(merge.fields)
    assert fields["Stage"] == "Auto-merge"
    assert fields["Branch"] == f"{BRANCH} @ {SHA[:7]}"
    assert "PR" not in fields


def test_other_exceptions_propagate(scripted: _Scripted) -> None:
    scripted.attempt = RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        _run()


@pytest.mark.parametrize(
    ("setup", "warning"),
    [
        pytest.param(
            {"pr": _pr(NEW_SHA)},
            f"Auto-merge skipped: PR head no longer matches verified {SHA}",
            id="looked-up-head-differs",
        ),
        pytest.param(
            {"check": MergeCheck("pr_changed")},
            f"Auto-merge skipped: PR head no longer matches verified {SHA}",
            id="check-pr-changed",
        ),
        pytest.param(
            {"check": MergeCheck("alert_check_failed", "scan run failed")},
            "Auto-merge alert check failed: scan run failed",
            id="alert-check-failed",
        ),
        pytest.param(
            {"attempt": MergeAttempt("pr_changed", _merge("refused", 409))},
            "Auto-merge skipped: PR changed (409)",
            id="409",
        ),
        pytest.param(
            {"attempt": MergeAttempt("rate_limited", _merge("error", 429))},
            "Auto-merge stopped: GitHub returned 429",
            id="429",
        ),
        pytest.param(
            {"attempt": REFUSED, "state": "dirty"},
            "Auto-merge skipped: PR is dirty",
            id="dirty",
        ),
        pytest.param(
            {"attempt": REFUSED, "state": "behind"},
            "Auto-merge skipped: PR is behind",
            id="behind",
        ),
        pytest.param(
            {"attempt": REFUSED, "state": "clean"},
            "Auto-merge failed: HTTP 405 not mergeable"
            " (outcome=refused, status=405, mergeable_state=clean)",
            id="merge-failed",
        ),
        pytest.param(
            {"attempt": _github_error(401)},
            "Auto-merge failed: ",
            id="401",
        ),
    ],
)
def test_logs_why_it_did_not_merge(
    scripted: _Scripted,
    caplog: pytest.LogCaptureFixture,
    setup: dict[str, Any],
    warning: str,
) -> None:
    for name, value in setup.items():
        setattr(scripted, name, value)

    with caplog.at_level(logging.WARNING, logger=_ACTION):
        _run()

    texts = [
        r.getMessage()
        for r in caplog.records
        if r.name == _ACTION and r.levelno == logging.WARNING
    ]
    assert len(texts) == 1
    assert texts[0].startswith(warning)
