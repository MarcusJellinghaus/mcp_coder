"""Tests for the checks that stop ``run_llm_rebase`` on a moved branch."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from mcp_coder.workflow_steps.rebase import check_loop as check_loop_module
from mcp_coder.workflow_steps.rebase import engine as rebase_module
from mcp_coder.workflow_steps.rebase.checks import FailureKey
from mcp_coder.workflow_steps.rebase.engine import run_llm_rebase
from tests.conftest import BareRemote
from tests.rebase_fixtures import _run


class TestFirstCheck:
    """A stop before the rebase: nothing has changed, so no restore."""

    def test_moved_stops_before_anything_changes(
        self, patched: SimpleNamespace, tmp_path: Path
    ) -> None:
        patched.merge_base.return_value = "false"

        result = _run(tmp_path)

        assert (result.reason, result.needs_human) == ("branch_moved", False)
        patched.checks.assert_not_called()
        patched.reset.assert_not_called()
        patched.push.assert_not_called()

    def test_error_stops_before_anything_changes(
        self, patched: SimpleNamespace, tmp_path: Path
    ) -> None:
        patched.merge_base.side_effect = RuntimeError("boom")

        result = _run(tmp_path)

        assert (result.reason, result.needs_human) == ("push_failed", False)
        patched.checks.assert_not_called()
        patched.reset.assert_not_called()
        patched.push.assert_not_called()


class TestSecondCheck:
    """A stop just before the push: the rebase is undone."""

    def test_moved_restores_and_does_not_push(
        self, patched: SimpleNamespace, tmp_path: Path
    ) -> None:
        patched.merge_base.side_effect = ["true", "false"]

        result = _run(tmp_path)

        assert (result.reason, result.needs_human) == ("branch_moved", False)
        patched.reset.assert_called_once()
        assert patched.reset.call_args.args[1] == "presha"
        patched.push.assert_not_called()

    def test_error_restores_and_does_not_push(
        self, patched: SimpleNamespace, tmp_path: Path
    ) -> None:
        patched.merge_base.side_effect = ["true", RuntimeError("boom")]

        result = _run(tmp_path)

        assert (result.reason, result.needs_human) == ("push_failed", False)
        patched.reset.assert_called_once()
        assert patched.reset.call_args.args[1] == "presha"
        patched.push.assert_not_called()


def test_both_checks_pass_pushes(patched: SimpleNamespace, tmp_path: Path) -> None:
    result = _run(tmp_path)

    assert result.reason == "ok"
    assert patched.merge_base.call_count == 2
    patched.reset.assert_not_called()
    patched.push.assert_called_once()


@pytest.fixture
def all_checks(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Stub everything but git around the workflow; return the checks stub.

    One request is bound (``test@quick``); the stub replaces ``_run_check``.
    """
    checks = MagicMock(return_value=(set(), ""))
    monkeypatch.setattr(rebase_module, "_preflight", lambda _pd: None)
    monkeypatch.setattr(
        rebase_module, "_resolve_base_branch", lambda _pd, _arg: ("main", None)
    )
    monkeypatch.setattr(rebase_module, "prepare_llm_environment", lambda _pd: {})
    monkeypatch.setattr(rebase_module, "get_binding", lambda _pd, _e: ("test@quick",))
    monkeypatch.setattr(check_loop_module, "_run_check", checks)
    return checks


def _run_real(remote: BareRemote) -> str:
    return run_llm_rebase(remote.local_dir, provider="claude").reason


@pytest.mark.git_integration
class TestRealGit:
    """Every case moves the base: otherwise ``needs_rebase`` ends ``ok`` early."""

    def test_foreign_commit_before_the_run(
        self, bare_remote: BareRemote, all_checks: MagicMock
    ) -> None:
        bare_remote.move_base("base2")
        foreign_sha = bare_remote.push_foreign("foreign1")

        reason = _run_real(bare_remote)

        # One comparison, so that a failure shows the reason and the remote together.
        assert (reason, bare_remote.remote_sha()) == ("branch_moved", foreign_sha)
        all_checks.assert_not_called()

    def test_foreign_commit_fetched_just_before_the_push(
        self, bare_remote: BareRemote, all_checks: MagicMock
    ) -> None:
        bare_remote.move_base("base2")
        pre_sha = bare_remote.local.head.commit.hexsha
        pushed: list[str] = []

        def foreign_push_on_verification(
            _project_dir: Path, _request: str
        ) -> tuple[set[FailureKey], str]:
            if all_checks.call_count == 1:
                pushed.append(bare_remote.push_foreign("foreign1"))
                bare_remote.local.git.fetch("origin")
            return set(), ""

        all_checks.side_effect = foreign_push_on_verification

        reason = _run_real(bare_remote)

        assert (
            reason,
            bare_remote.remote_sha(),
            bare_remote.local.head.commit.hexsha,
        ) == ("branch_moved", pushed[0], pre_sha)

    def test_normal_rebase_pushes(
        self, bare_remote: BareRemote, all_checks: MagicMock
    ) -> None:
        base_sha = bare_remote.move_base("base2")
        bare_remote.commit_local("local1")

        reason = _run_real(bare_remote)

        local_head = bare_remote.local.head.commit.hexsha
        assert (reason, bare_remote.remote_sha()) == ("ok", local_head)
        assert base_sha in bare_remote.remote_log()
        assert all_checks.call_count == 1
