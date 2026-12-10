"""Favourite UI handlers: Add to / Remove from favourites write the local list."""

from __future__ import annotations

from pathlib import Path

import pytest

from mcp_coder.hub.core.model import IssueKey, RepoName
from mcp_coder.hub.core.results import ActionResult
from tests.hub.conftest import DEFAULT_REPO, FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("PySide6.QtWidgets")

# pylint: disable=wrong-import-position
from mcp_coder.hub.ui import extensions  # noqa: E402
from mcp_coder.hub.ui.favourite_dialog import set_favourite_handler  # noqa: E402

KEY: IssueKey = (DEFAULT_REPO, 7)
REPO = RepoName("repo")


def _no_run(action_id: str, key: IssueKey | None, repo: RepoName | None) -> None:
    raise AssertionError(f"unexpected run_action({action_id!r}, {key!r}, {repo!r})")


@pytest.mark.parametrize("on", [True, False])
def test_ok_result_sets_the_local_favourite(tmp_path: Path, on: bool) -> None:
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    set_favourite_handler(ActionResult(ok=True), KEY, REPO, engine, _no_run, on=on)
    assert engine.local_favourites_set == [(KEY, on)]


def test_failed_result_does_nothing(tmp_path: Path) -> None:
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    set_favourite_handler(
        ActionResult(ok=False, message="row is busy"),
        KEY,
        REPO,
        engine,
        _no_run,
        on=True,
    )
    assert not engine.local_favourites_set


def test_missing_key_does_nothing(tmp_path: Path) -> None:
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    set_favourite_handler(ActionResult(ok=True), None, REPO, engine, _no_run, on=True)
    assert not engine.local_favourites_set


@pytest.mark.parametrize(
    ("action_id", "on"), [("add_favourite", True), ("remove_favourite", False)]
)
def test_ui_actions_map_both_ids(tmp_path: Path, action_id: str, on: bool) -> None:
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    handler = extensions.UI_ACTIONS[action_id]
    handler(ActionResult(ok=True), KEY, REPO, engine, _no_run)
    assert engine.local_favourites_set == [(KEY, on)]
