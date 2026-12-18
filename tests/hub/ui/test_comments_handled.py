"""Qt-free tests for ``hub.ui.comments_handled``: the Mark comments handled handler."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

import pytest

from mcp_coder.hub.core.model import IssueKey, RepoName
from mcp_coder.hub.core.results import ActionResult
from mcp_coder.hub.ui.comments_handled import mark_comments_handled_handler
from tests.hub.fakes import FakeEngine

KEY: IssueKey = ("Owner/Repo", 42)
REPO = RepoName("repo")
_SECONDS_UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+00:00$")


def _no_run(action_id: str, key: IssueKey | None, repo: RepoName | None) -> None:
    raise AssertionError(f"unexpected run_action({action_id!r}, {key!r}, {repo!r})")


def test_ok_result_stores_now_and_refreshes_pr_health(tmp_path: Path) -> None:
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    before = datetime.now(UTC).replace(microsecond=0)

    mark_comments_handled_handler(ActionResult(ok=True), KEY, REPO, engine, _no_run)

    after = datetime.now(UTC)
    stored = engine.settings.get("prs.comments_handled")
    assert list(stored) == ["owner/repo#42"]
    value = stored["owner/repo#42"]
    assert _SECONDS_UTC.match(value)
    assert before <= datetime.fromisoformat(value) <= after
    assert engine.refreshes == [("pr_health", False)]


def test_ok_result_keeps_other_entries(tmp_path: Path) -> None:
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    engine.settings.update(
        "prs.comments_handled",
        lambda _old: {"owner/repo#7": "2026-01-01T00:00:00+00:00"},
    )

    mark_comments_handled_handler(ActionResult(ok=True), KEY, REPO, engine, _no_run)

    stored = engine.settings.get("prs.comments_handled")
    assert set(stored) == {"owner/repo#7", "owner/repo#42"}


def test_failed_result_does_nothing(tmp_path: Path) -> None:
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    mark_comments_handled_handler(
        ActionResult(ok=False, message="row is busy"), KEY, REPO, engine, _no_run
    )
    assert not engine.settings.get("prs.comments_handled")
    assert not engine.refreshes


def test_missing_key_does_nothing(tmp_path: Path) -> None:
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    mark_comments_handled_handler(ActionResult(ok=True), None, REPO, engine, _no_run)
    assert not engine.settings.get("prs.comments_handled")
    assert not engine.refreshes


@pytest.mark.hub_ui_integration
def test_ui_actions_maps_the_handler() -> None:
    pytest.importorskip("PySide6.QtWidgets")
    # pylint: disable-next=import-outside-toplevel
    from mcp_coder.hub.ui import extensions  # noqa: PLC0415  # needs PySide6

    assert (
        extensions.UI_ACTIONS["mark_comments_handled"] is mark_comments_handled_handler
    )
