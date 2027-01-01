"""Tests for hub.core.actions.menu: ``repos``, ``open_config``, ``run_verify``."""

from __future__ import annotations

import sys
from dataclasses import replace
from typing import Any

import pytest

from mcp_coder.hub.core.actions import ACTIONS, menu
from mcp_coder.hub.core.actions.base import ActionContext
from mcp_coder.hub.core.actions.menu import (
    CONFIG_ERROR,
    OPEN_CONFIG,
    REPOS,
    RUN_VERIFY,
    ReposPayload,
)
from mcp_coder.hub.core.model import CONFIG_ERROR_ACTION, ConfigProblem, RepoName
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.results import ActionResult
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.ui_registry import MENU_ENTRIES
from mcp_coder.utils.subprocess_runner import CommandResult
from tests.hub.builders import make_config_problem, make_registry, make_snapshot


def _ctx(no_launch: bool = False) -> ActionContext:
    return ActionContext(
        options=HubOptions(no_launch=no_launch),
        settings=Settings({}),
        registry=make_registry("a", "b"),
        snapshot=make_snapshot(),
        repo=None,
    )


def test_repos_is_registered_global_and_always_applies() -> None:
    assert REPOS in ACTIONS
    assert REPOS.scope == "global"
    assert REPOS.label == "Repos…"
    assert REPOS.busy_label is None
    assert REPOS.applies(None, None, make_snapshot()) is True


def test_settings_menu_lists_repos_open_config_run_verify() -> None:
    entries = sorted(
        (e for e in MENU_ENTRIES if e.menu == "Settings"), key=lambda e: e.order
    )
    assert [(e.label, e.action_id) for e in entries] == [
        ("Repos…", "repos"),
        ("Open config", "open_config"),
        ("Run verify", "run_verify"),
    ]


def test_repos_payload_lists_every_repo_and_no_launch() -> None:
    ctx = _ctx(no_launch=True)
    result = REPOS.run(ctx, None)
    assert result.ok is True
    assert not result.refresh
    assert result.payload == ReposPayload(
        repos=(RepoName("a"), RepoName("b")), no_launch=True, snapshot=ctx.snapshot
    )


def test_open_config_is_registered_global_and_always_applies() -> None:
    assert OPEN_CONFIG in ACTIONS
    assert OPEN_CONFIG.id == "open_config"
    assert OPEN_CONFIG.scope == "global"
    assert OPEN_CONFIG.label == "Open config"
    assert OPEN_CONFIG.order == 40
    assert OPEN_CONFIG.applies(None, None, make_snapshot()) is True


def test_open_config_run_is_an_ok_no_op() -> None:
    assert OPEN_CONFIG.run(_ctx(), None) == ActionResult(ok=True)


def test_config_error_is_registered_global_and_always_applies() -> None:
    assert CONFIG_ERROR in ACTIONS
    assert ACTIONS.index(CONFIG_ERROR) == ACTIONS.index(RUN_VERIFY) + 1
    assert CONFIG_ERROR.id == CONFIG_ERROR_ACTION
    assert CONFIG_ERROR.scope == "global"
    assert CONFIG_ERROR.order == 55
    assert CONFIG_ERROR.applies(None, None, make_snapshot()) is True


@pytest.mark.parametrize(
    "problem", [make_config_problem(), None], ids=["error", "gone"]
)
def test_config_error_payload_is_the_snapshot_problem(
    problem: ConfigProblem | None,
) -> None:
    ctx = replace(_ctx(), snapshot=make_snapshot(config_error=problem))
    assert CONFIG_ERROR.run(ctx, None) == ActionResult(ok=True, payload=problem)


def _patch_verify(
    monkeypatch: pytest.MonkeyPatch, result: CommandResult
) -> list[tuple[list[str], dict[str, Any]]]:
    calls: list[tuple[list[str], dict[str, Any]]] = []

    def fake_execute(command: list[str], **kwargs: Any) -> CommandResult:
        calls.append((command, kwargs))
        return result

    monkeypatch.setattr(menu, "execute_command", fake_execute)
    return calls


def test_run_verify_is_registered_global_and_always_applies() -> None:
    assert RUN_VERIFY in ACTIONS
    assert RUN_VERIFY.id == "run_verify"
    assert RUN_VERIFY.scope == "global"
    assert RUN_VERIFY.label == "Run verify"
    assert RUN_VERIFY.order == 50
    assert RUN_VERIFY.applies(None, None, make_snapshot()) is True


def test_run_verify_runs_mcp_coder_verify_with_300_s_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _patch_verify(
        monkeypatch,
        CommandResult(return_code=0, stdout="ok\n", stderr="", timed_out=False),
    )
    RUN_VERIFY.run(_ctx(), None)
    assert calls == [
        ([sys.executable, "-m", "mcp_coder", "verify"], {"timeout_seconds": 300})
    ]


def test_run_verify_nonzero_exit_is_ok_with_output_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_verify(
        monkeypatch,
        CommandResult(return_code=1, stdout="out\n", stderr="err\n", timed_out=False),
    )
    result = RUN_VERIFY.run(_ctx(), None)
    assert result.ok is True
    assert result.payload == "out\nerr\n"
    assert result.message == "verify exited with 1"


def test_run_verify_timeout_is_not_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_verify(
        monkeypatch,
        CommandResult(return_code=-1, stdout="", stderr="", timed_out=True),
    )
    result = RUN_VERIFY.run(_ctx(), None)
    assert result.ok is False
    assert result.message == "verify timed out after 300 s"
    assert result.payload is None


def test_run_verify_start_failure_is_not_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_verify(
        monkeypatch,
        CommandResult(
            return_code=-1,
            stdout="",
            stderr="",
            timed_out=False,
            execution_error="no such file",
        ),
    )
    result = RUN_VERIFY.run(_ctx(), None)
    assert result.ok is False
    assert result.message == "verify failed to start: no such file"
    assert result.payload is None
