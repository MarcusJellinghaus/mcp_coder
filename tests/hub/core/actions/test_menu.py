"""Tests for hub.core.actions.menu: the ``repos`` and ``open_config`` actions."""

from __future__ import annotations

from mcp_coder.hub.core.actions import ACTIONS
from mcp_coder.hub.core.actions.base import ActionContext
from mcp_coder.hub.core.actions.menu import OPEN_CONFIG, REPOS, ReposPayload
from mcp_coder.hub.core.model import RepoName
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.results import ActionResult
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.ui_registry import MENU_ENTRIES
from tests.hub.conftest import make_registry, make_snapshot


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


def test_settings_menu_lists_repos_then_open_config() -> None:
    entries = sorted(
        (e for e in MENU_ENTRIES if e.menu == "Settings"), key=lambda e: e.order
    )
    assert [(e.label, e.action_id) for e in entries][:2] == [
        ("Repos…", "repos"),
        ("Open config", "open_config"),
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
