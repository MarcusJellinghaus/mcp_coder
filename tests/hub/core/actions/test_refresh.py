"""Tests for hub.core.actions.refresh: ``refresh`` and ``full_refresh``."""

from __future__ import annotations

from mcp_coder.hub.core.actions import ACTIONS
from mcp_coder.hub.core.actions.base import ActionContext
from mcp_coder.hub.core.actions.refresh import FULL_REFRESH, REFRESH
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.ui_registry import MENU_ENTRIES
from tests.hub.conftest import EngineFactory, FakeSource, make_snapshot, wait_for


def _ctx() -> ActionContext:
    return ActionContext(
        options=HubOptions(),
        settings=Settings({}),
        registry=RepoRegistry(),
        snapshot=make_snapshot(),
        repo=None,
    )


def test_refresh_requests_an_incremental_issue_cache_poll() -> None:
    result = REFRESH.run(_ctx(), None)
    assert result.ok is True
    assert result.refresh == {"issue_cache": False}


def test_full_refresh_requests_a_full_issue_cache_poll() -> None:
    result = FULL_REFRESH.run(_ctx(), None)
    assert result.ok is True
    assert result.refresh == {"issue_cache": True}


def test_both_are_global_without_busy_label() -> None:
    for action in (REFRESH, FULL_REFRESH):
        assert action.scope == "global"
        assert action.busy_label is None
        assert action.applies(None, None, make_snapshot()) is True
    assert REFRESH in ACTIONS and FULL_REFRESH in ACTIONS


def test_menu_entries_name_registered_actions() -> None:
    ids = {action.id for action in ACTIONS}
    assert {entry.action_id for entry in MENU_ENTRIES} <= ids


def test_full_refresh_reaches_the_source_as_full(
    engine_factory: EngineFactory,
) -> None:
    src = FakeSource("issue_cache")
    engine = engine_factory(sources=[src], actions=[REFRESH, FULL_REFRESH])
    engine.start()
    wait_for(lambda: src.polls == 1)
    engine.run_action("full_refresh").result(5)
    wait_for(lambda: src.polls == 2)
    assert src.contexts[-1].full is True
    engine.run_action("refresh").result(5)
    wait_for(lambda: src.polls == 3)
    assert src.contexts[-1].full is False
