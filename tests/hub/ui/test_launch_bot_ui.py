"""Launch bot in the window: the toolbar toggle and the repo dialog entry."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core import settings_ui
from mcp_coder.hub.core.actions import repo_extras
from mcp_coder.hub.core.actions.menu import ReposPayload
from mcp_coder.hub.core.cycles import bot_config
from mcp_coder.hub.core.model import RepoName
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.results import ActionResult
from mcp_coder.hub.core.settings import SettingsStore
from mcp_coder.hub.core.ui_registry import LAUNCH_BOT_TOOLTIP
from tests.hub.builders import make_snapshot
from tests.hub.conftest import FakeActionRunner, FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

A = RepoName("a")
B = RepoName("b")
_B_ERROR = "executor_job_path missing"


def _load_repo_config(repo: str) -> dict[str, Any]:
    return {"repo": repo}


def _validate_repo_config(repo: str, config: dict[str, Any]) -> None:
    del config
    if repo == B:
        raise ValueError(_B_ERROR)


@pytest.fixture(autouse=True)
def _bot_config(monkeypatch: pytest.MonkeyPatch) -> None:
    """Repo ``a`` has a valid executor config, repo ``b`` misses its job path."""
    monkeypatch.setattr(bot_config, "load_repo_config", _load_repo_config)
    monkeypatch.setattr(bot_config, "validate_repo_config", _validate_repo_config)


def _unset(keys: list[tuple[str, str, str | None]]) -> dict[tuple[str, str], Any]:
    return {(section, key): None for section, key, _env in keys}


def _no_workspace_base() -> Any:
    raise ValueError("workspace_base not configured")


@pytest.fixture(autouse=True)
def _no_config_toml(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every other repo setting reads unset values, never the real config.toml."""
    monkeypatch.setattr(settings_ui, "get_config_values", _unset)
    monkeypatch.setattr(repo_extras, "get_config_values", _unset)
    monkeypatch.setattr(repo_extras, "load_vscodeclaude_config", _no_workspace_base)


def _dialogs() -> list[Any]:
    from PySide6.QtWidgets import QApplication

    from mcp_coder.hub.ui.repo_dialog import RepoDialog

    return [
        widget
        for widget in QApplication.topLevelWidgets()
        if isinstance(widget, RepoDialog) and widget.isVisible()
    ]


@pytest.fixture(name="open_dialog")
def fixture_open_dialog(
    qtbot: Any, make_hub_window: Callable[..., Any]
) -> Iterator[Callable[[FakeEngine, bool], Any]]:
    """Return ``open(engine, no_launch) -> dialog`` via Settings → Repos…."""

    def open_(engine: FakeEngine, no_launch: bool) -> Any:
        payload = ReposPayload(
            repos=(A, B), no_launch=no_launch, snapshot=make_snapshot()
        )
        engine.runner = FakeActionRunner(
            {"repos": ActionResult(ok=True, payload=payload)}
        )
        window = make_hub_window(engine, HubOptions(no_launch=no_launch))
        entry = next(
            a for a in window.menu("Settings").actions() if a.text() == "Repos…"
        )
        entry.trigger()
        qtbot.waitUntil(lambda: len(_dialogs()) == 1, timeout=2000)
        return _dialogs()[0]

    yield open_
    for dialog in _dialogs():
        dialog.close()


def test_toolbar_toggle_writes_launch_bot(
    make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    path = tmp_path / "toggle_hub.json"
    engine = FakeEngine(settings_path=path)
    window = make_hub_window(engine)

    toggle = window.toggle_actions["launch_bot"]
    assert toggle.isEnabled()
    assert not toggle.isChecked()
    assert toggle.toolTip() == LAUNCH_BOT_TOOLTIP

    toggle.setChecked(True)
    assert SettingsStore(path).get("launch.bot") is True


def test_no_launch_disables_the_toolbar_toggle(
    make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    path = tmp_path / "no_launch_hub.json"
    engine = FakeEngine(settings_path=path)
    engine.settings.update("launch.bot", lambda _old: True, notify=False)

    window = make_hub_window(engine, HubOptions(no_launch=True))

    toggle = window.toggle_actions["launch_bot"]
    assert not toggle.isEnabled()
    assert not toggle.isChecked()
    assert toggle.text() == "Launch bot: OFF (--no-launch)"
    assert SettingsStore(path).get("launch.bot") is True


def test_repo_dialog_entry_follows_the_executor_config(
    open_dialog: Callable[[FakeEngine, bool], Any], tmp_path: Path
) -> None:
    path = tmp_path / "dialog_hub.json"
    dialog = open_dialog(FakeEngine(settings_path=path), False)

    bot_a, bot_b = dialog.widgets[(A, "bot")], dialog.widgets[(B, "bot")]
    assert bot_a.isEnabled()
    assert bot_a.toolTip() == LAUNCH_BOT_TOOLTIP
    assert not bot_b.isEnabled()
    assert bot_b.toolTip() == _B_ERROR
    assert not bot_b.isChecked()

    assert bot_a.isChecked()
    bot_a.setChecked(False)
    assert SettingsStore(path).get("repos.a.bot") is False


def test_no_launch_disables_both_repo_entries(
    open_dialog: Callable[[FakeEngine, bool], Any], tmp_path: Path
) -> None:
    dialog = open_dialog(FakeEngine(settings_path=tmp_path / "nl_hub.json"), True)

    assert not dialog.widgets[(A, "bot")].isEnabled()
    assert not dialog.widgets[(B, "bot")].isEnabled()
