"""Tests for hub.core.actions.menu: the ``repos`` action."""

from __future__ import annotations

from mcp_coder.hub.core.actions import ACTIONS
from mcp_coder.hub.core.actions.base import ActionContext
from mcp_coder.hub.core.actions.menu import REPOS, ReposPayload
from mcp_coder.hub.core.model import RepoName
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.ui_registry import MENU_ENTRIES
from tests.hub.conftest import make_registry, make_snapshot


def test_repos_is_registered_global_and_always_applies() -> None:
    assert REPOS in ACTIONS
    assert REPOS.scope == "global"
    assert REPOS.label == "Repos…"
    assert REPOS.busy_label is None
    assert REPOS.applies(None, None, make_snapshot()) is True


def test_repos_menu_entry_under_settings() -> None:
    entry = next(e for e in MENU_ENTRIES if e.action_id == "repos")
    assert (entry.menu, entry.label) == ("Settings", "Repos…")


def test_repos_payload_lists_every_repo_and_no_launch() -> None:
    snapshot = make_snapshot()
    ctx = ActionContext(
        options=HubOptions(no_launch=True),
        settings=Settings({}),
        registry=make_registry("a", "b"),
        snapshot=snapshot,
        repo=None,
    )
    result = REPOS.run(ctx, None)
    assert result.ok is True
    assert not result.refresh
    assert result.payload == ReposPayload(
        repos=(RepoName("a"), RepoName("b")), no_launch=True, snapshot=snapshot
    )
