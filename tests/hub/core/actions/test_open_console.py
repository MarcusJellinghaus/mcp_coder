"""Tests for hub.core.actions.open_console: open a build's Jenkins console."""

from __future__ import annotations

import webbrowser

import pytest

from mcp_coder.hub.core.actions import ACTIONS
from mcp_coder.hub.core.actions.base import ActionContext
from mcp_coder.hub.core.actions.open_console import OPEN_CONSOLE, console_url
from mcp_coder.hub.core.assess.jenkins_cell import JENKINS_CELL, JenkinsCell
from mcp_coder.hub.core.model import CellMap, RowView
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.settings import Settings
from tests.hub.conftest import NOW, make_row, make_snapshot


def _cell(url: str) -> JenkinsCell:
    return JenkinsCell(
        number=412,
        status="success",
        url=url,
        waiting=False,
        running_minutes=None,
        step="implement",
        start=NOW,
        duration_ms=1000,
        label="repo - #1 - implement",
    )


def _row(url: str | None) -> RowView:
    values = {JENKINS_CELL.name: _cell(url)} if url is not None else {}
    return make_row(cells=CellMap(values))


def _ctx() -> ActionContext:
    return ActionContext(
        options=HubOptions(),
        settings=Settings({}),
        registry=RepoRegistry(),
        snapshot=make_snapshot(),
        repo=None,
    )


class _Browser:
    def __init__(self, result: bool) -> None:
        self.result = result
        self.urls: list[str] = []

    def open(self, url: str) -> bool:
        self.urls.append(url)
        return self.result


@pytest.fixture(name="browser")
def fixture_browser(monkeypatch: pytest.MonkeyPatch) -> _Browser:
    fake = _Browser(True)
    monkeypatch.setattr(webbrowser, "open", fake.open)
    return fake


@pytest.mark.parametrize(
    "url",
    ["https://jenkins/job/x/412/", "https://jenkins/job/x/412"],
    ids=["trailing_slash", "no_trailing_slash"],
)
def test_console_url_appends_console(url: str) -> None:
    assert console_url(_row(url)) == "https://jenkins/job/x/412/console"


def test_console_url_is_none_without_a_build() -> None:
    assert console_url(None) is None
    assert console_url(_row(None)) is None
    assert console_url(_row("")) is None


def test_applies_only_with_a_build_url() -> None:
    snapshot = make_snapshot()
    assert OPEN_CONSOLE.applies(_row("https://jenkins/job/x/412/"), None, snapshot)
    assert not OPEN_CONSOLE.applies(_row(""), None, snapshot)
    assert not OPEN_CONSOLE.applies(_row(None), None, snapshot)
    assert not OPEN_CONSOLE.applies(None, None, snapshot)


def test_run_opens_the_console_once(browser: _Browser) -> None:
    result = OPEN_CONSOLE.run(_ctx(), _row("https://jenkins/job/x/412/"))
    assert result.ok is True
    assert result.message == ""
    assert browser.urls == ["https://jenkins/job/x/412/console"]


def test_run_reports_a_browser_that_did_not_open(browser: _Browser) -> None:
    browser.result = False
    result = OPEN_CONSOLE.run(_ctx(), _row("https://jenkins/job/x/412/"))
    assert result.ok is False
    assert result.message == "could not open https://jenkins/job/x/412/console"


def test_run_without_a_build_opens_nothing(browser: _Browser) -> None:
    result = OPEN_CONSOLE.run(_ctx(), _row(None))
    assert result.ok is False
    assert result.message == "no Jenkins build"
    assert not browser.urls


def test_is_a_registered_row_action() -> None:
    assert OPEN_CONSOLE in ACTIONS
    assert OPEN_CONSOLE.id == "open_console"
    assert OPEN_CONSOLE.scope == "row"
    assert OPEN_CONSOLE.order == 60
