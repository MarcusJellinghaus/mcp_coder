"""Settings → Repos… and the repo settings dialog."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, cast

import pytest

from mcp_coder.hub.core import actions as core_actions
from mcp_coder.hub.core import settings_ui
from mcp_coder.hub.core.actions import repo_extras
from mcp_coder.hub.core.actions.base import Action, ActionContext
from mcp_coder.hub.core.actions.menu import ReposPayload
from mcp_coder.hub.core.cycles import bot_config
from mcp_coder.hub.core.cycles.bot_config import BotConfigProblem
from mcp_coder.hub.core.model import HubSnapshot, RepoName, RowView
from mcp_coder.hub.core.results import ActionResult
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.settings_ui import SHOW, RepoSetting, RepoSettingKind
from mcp_coder.hub.ui.base import HubEngineLike, RunAction
from tests.hub.builders import make_snapshot
from tests.hub.conftest import FakeActionRunner, FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

A = RepoName("a")
B = RepoName("b")


def _value(repo: RepoName, settings: Settings, snapshot: HubSnapshot) -> Any:
    del settings, snapshot
    return f"value of {repo}"


def _setting(
    setting_id: str, kind: RepoSettingKind, key: str | None = None
) -> RepoSetting:
    return RepoSetting(
        id=setting_id,
        label=setting_id.capitalize(),
        order=50,
        kind=kind,
        key=key,
        value=_value,
        tooltip=f"{setting_id} tip",
    )


def _no_config_toml(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every repo setting read unset values instead of the real config.toml."""

    def fake_get_config_values(
        keys: list[tuple[str, str, str | None]],
    ) -> dict[tuple[str, str], Any]:
        return {(section, key): None for section, key, _env in keys}

    def no_workspace_base() -> Any:
        raise ValueError("workspace_base not configured")

    monkeypatch.setattr(settings_ui, "get_config_values", fake_get_config_values)
    monkeypatch.setattr(repo_extras, "get_config_values", fake_get_config_values)
    monkeypatch.setattr(repo_extras, "load_vscodeclaude_config", no_workspace_base)


def _payload(no_launch: bool = False) -> ReposPayload:
    return ReposPayload(repos=(A, B), no_launch=no_launch, snapshot=make_snapshot())


def _dialogs() -> list[Any]:
    from PySide6.QtWidgets import QApplication

    from mcp_coder.hub.ui.repo_dialog import RepoDialog

    return [
        widget
        for widget in QApplication.topLevelWidgets()
        if isinstance(widget, RepoDialog) and widget.isVisible()
    ]


@pytest.fixture(autouse=True)
def _usable_bot_config(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give every repo a valid executor config, so no test reads ``config.toml``."""
    monkeypatch.setattr(bot_config, "load_repo_config", lambda repo: {"repo": repo})
    monkeypatch.setattr(bot_config, "validate_repo_config", lambda repo, cfg: None)


@pytest.fixture(name="open_dialog")
def fixture_open_dialog(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> Iterator[Callable[..., tuple[Any, Any]]]:
    """Return ``open(payload, results=None) -> (window, dialog)``.

    Opens the dialog through Settings → Repos… with the runner scripted to
    return ``payload``; every dialog still open is closed at teardown.
    """

    def open_(
        payload: ReposPayload,
        results: dict[str, ActionResult] | None = None,
        engine: FakeEngine | None = None,
    ) -> tuple[Any, Any]:
        scripted = {"repos": ActionResult(ok=True, payload=payload), **(results or {})}
        if engine is None:
            engine = FakeEngine(settings_path=tmp_path / "hub.json")
        engine.runner = FakeActionRunner(scripted)
        window = make_hub_window(engine)
        entry = next(
            a for a in window.menu("Settings").actions() if a.text() == "Repos…"
        )
        entry.trigger()
        qtbot.waitUntil(lambda: len(_dialogs()) == 1, timeout=2000)
        return window, _dialogs()[0]

    yield open_
    for dialog in _dialogs():
        dialog.close()


def test_settings_menu_opens_the_repo_dialog(
    open_dialog: Callable[..., tuple[Any, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    _no_config_toml(monkeypatch)
    window, dialog = open_dialog(_payload())
    assert window.engine.runner.calls == [("repos", None, None)]
    assert dialog.windowTitle() == "Repos"
    assert not dialog.isModal()
    assert list(dialog.widgets) == [
        (r, s)
        for r in (A, B)
        for s in (
            "github",
            "show",
            "interactive",
            "bot",
            "chores",
            "verify_repo",
            "open_repo_session",
            "auto_merge",
            "chore_label",
        )
    ]


def test_dialog_is_a_table_with_one_row_per_repo(
    open_dialog: Callable[..., tuple[Any, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    _no_config_toml(monkeypatch)
    _window, dialog = open_dialog(_payload())
    table = dialog.table
    assert table.rowCount() == 2
    assert table.verticalHeader().isHidden()
    headers = [table.horizontalHeaderItem(c) for c in range(table.columnCount())]
    assert [h.text() for h in headers] == [
        "Repo",
        "Show",
        "Interactive",
        "Bot",
        "Chores",
        "Verify",
        "Open session",
        "auto_merge",
        "Chore label",
    ]
    assert [h.toolTip() for h in headers] == [
        "GitHub",
        "Show",
        "Launch interactive",
        "Launch bot",
        "Chore issues",
        "Verify",
        "Open session",
        "auto_merge",
        "Chore label",
    ]
    assert table.cellWidget(1, 3) is dialog.widgets[(B, "bot")]
    assert table.cellWidget(0, 0) is dialog.widgets[(A, "github")]
    assert dialog.widgets[(A, "verify_repo")].text() == "Verify"
    assert dialog.widgets[(A, "open_repo_session")].text() == "Open session"


def test_no_launch_disables_the_launch_toggle_cells_with_their_tooltips(
    open_dialog: Callable[..., tuple[Any, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    from mcp_coder.hub.core.settings_ui import INTERACTIVE, LAUNCH_BOT

    _no_config_toml(monkeypatch)
    _window, dialog = open_dialog(_payload(no_launch=True))
    for repo in (A, B):
        interactive = dialog.widgets[(repo, "interactive")]
        bot = dialog.widgets[(repo, "bot")]
        assert not interactive.isEnabled()
        assert not bot.isEnabled()
        assert interactive.toolTip() == INTERACTIVE.tooltip
        assert bot.toolTip() == LAUNCH_BOT.tooltip
        assert dialog.widgets[(repo, "show")].isEnabled()


def test_failed_repos_result_opens_no_dialog(qtbot: Any, tmp_path: Path) -> None:
    del qtbot
    from mcp_coder.hub.ui.repo_dialog import open_repo_dialog

    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    before = len(_dialogs())

    open_repo_dialog(
        ActionResult(ok=False, message="hub is stopping"),
        None,
        None,
        engine,
        lambda action_id, key, repo: None,
    )

    assert len(_dialogs()) == before


def test_show_checkbox_reflects_and_writes_the_setting(
    open_dialog: Callable[..., tuple[Any, Any]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _no_config_toml(monkeypatch)
    engine = FakeEngine(settings_path=tmp_path / "show_hub.json")
    engine.settings.update("repos.a.show", lambda _old: False, notify=False)
    changes: list[tuple[str, Any, Any]] = []
    engine.settings.set_on_change(lambda *change: changes.append(change))

    _window, dialog = open_dialog(_payload(), engine=engine)
    show_a, show_b = dialog.widgets[(A, "show")], dialog.widgets[(B, "show")]
    assert show_a.isChecked() is False
    assert show_b.isChecked() is True
    assert show_b.toolTip() == SHOW.tooltip

    show_b.setChecked(False)
    assert engine.settings.get("repos.b.show") is False
    assert changes == [("repos.b.show", True, False)]


def test_readonly_shown_and_unknown_kind_skipped(
    open_dialog: Callable[..., tuple[Any, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        settings_ui,
        "REPO_SETTINGS",
        [
            SHOW,
            _setting("info", "readonly"),
            _setting("other", cast(RepoSettingKind, "unregistered")),
        ],
    )
    _window, dialog = open_dialog(_payload())
    assert dialog.widgets[(A, "info")].text() == "value of a"
    assert dialog.widgets[(B, "info")].toolTip() == "info tip"
    assert (A, "other") not in dialog.widgets


def test_registered_widget_kind_is_used(
    open_dialog: Callable[..., tuple[Any, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    from PySide6.QtWidgets import QLabel, QWidget

    from mcp_coder.hub.ui import repo_dialog

    def link(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        setting: RepoSetting,
        repo: RepoName,
        value: Any,
        engine: HubEngineLike,
        run_action: RunAction,
        disabled: bool,
    ) -> QWidget:
        del setting, engine, run_action, disabled
        return QLabel(f"link {repo}: {value}")

    monkeypatch.setattr(settings_ui, "REPO_SETTINGS", [_setting("link", "link")])
    monkeypatch.setitem(repo_dialog.WIDGET_KINDS, "link", link)
    _window, dialog = open_dialog(_payload())
    assert dialog.widgets[(B, "link")].text() == "link b: value of b"


@pytest.mark.parametrize("no_launch", [True, False])
def test_no_launch_disables_launch_toggles_only(
    open_dialog: Callable[..., tuple[Any, Any]],
    monkeypatch: pytest.MonkeyPatch,
    no_launch: bool,
) -> None:
    monkeypatch.setattr(
        settings_ui,
        "REPO_SETTINGS",
        [
            SHOW,
            _setting("interactive", "toggle", "repos.{repo}.interactive"),
            _setting("bot", "toggle", "repos.{repo}.bot"),
        ],
    )
    _window, dialog = open_dialog(_payload(no_launch=no_launch))
    for repo in (A, B):
        assert dialog.widgets[(repo, "show")].isEnabled()
        assert dialog.widgets[(repo, "interactive")].isEnabled() is not no_launch
        assert dialog.widgets[(repo, "bot")].isEnabled() is not no_launch


def _no_executor_for_a(repo: RepoName, settings: Settings) -> str | None:
    del settings
    return "no executor" if repo == A else None


@pytest.mark.parametrize("no_launch", [True, False])
def test_disabled_reason_disables_and_replaces_the_tooltip(
    open_dialog: Callable[..., tuple[Any, Any]],
    monkeypatch: pytest.MonkeyPatch,
    no_launch: bool,
) -> None:
    bot = RepoSetting(
        id="bot",
        label="Bot",
        order=50,
        kind="toggle",
        key="repos.{repo}.bot",
        value=_value,
        tooltip="bot tip",
        disabled=_no_executor_for_a,
    )
    monkeypatch.setattr(settings_ui, "REPO_SETTINGS", [SHOW, bot])
    _window, dialog = open_dialog(_payload(no_launch=no_launch))
    bot_a, bot_b = dialog.widgets[(A, "bot")], dialog.widgets[(B, "bot")]
    assert bot_a.isEnabled() is False
    assert bot_a.toolTip() == "no executor"
    assert bot_b.isEnabled() is not no_launch
    assert bot_b.toolTip() == "bot tip"


def _problem_for_a(problem: BotConfigProblem) -> Callable[[str], Any]:
    return lambda repo: problem if repo == A else None


@pytest.mark.parametrize(
    ("saved", "checked", "enabled"), [(None, False, False), (True, True, True)]
)
def test_bot_checkbox_of_a_repo_without_job_path(
    open_dialog: Callable[..., tuple[Any, Any]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    saved: bool | None,
    checked: bool,
    enabled: bool,
) -> None:
    _no_config_toml(monkeypatch)
    problem = BotConfigProblem(True, "no executor_job_path")
    monkeypatch.setattr(settings_ui, "bot_config_problem", _problem_for_a(problem))
    engine = FakeEngine(settings_path=tmp_path / "bot_hub.json")
    if saved is not None:
        engine.settings.update("repos.a.bot", lambda _old: saved, notify=False)

    _window, dialog = open_dialog(_payload(), engine=engine)
    bot_a = dialog.widgets[(A, "bot")]
    assert bot_a.isChecked() is checked
    assert bot_a.isEnabled() is enabled
    assert (bot_a.toolTip() == "no executor_job_path") is not enabled
    assert dialog.widgets[(B, "bot")].isChecked() is True
    assert dialog.widgets[(B, "bot")].isEnabled() is True


def test_bot_checkbox_of_an_invalid_executor_section_can_be_unticked(
    open_dialog: Callable[..., tuple[Any, Any]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _no_config_toml(monkeypatch)
    problem = BotConfigProblem(False, "repo_url missing")
    monkeypatch.setattr(settings_ui, "bot_config_problem", _problem_for_a(problem))
    engine = FakeEngine(settings_path=tmp_path / "invalid_hub.json")

    _window, dialog = open_dialog(_payload(), engine=engine)
    bot_a = dialog.widgets[(A, "bot")]
    assert bot_a.isChecked() is True
    assert bot_a.isEnabled() is True

    bot_a.setChecked(False)
    assert engine.settings.get("repos.a.bot") is False


def _ok(ctx: ActionContext, row: RowView | None) -> ActionResult:
    del ctx, row
    return ActionResult(ok=True)


def _always(row: RowView | None, repo: RepoName | None, snap: HubSnapshot) -> bool:
    del row, repo, snap
    return True


def test_dialog_widget_sends_repo_action_through_the_window(
    qtbot: Any,
    open_dialog: Callable[..., tuple[Any, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QPushButton, QWidget

    from mcp_coder.hub.ui import repo_dialog

    fake_repo = Action("fake_repo", "Fake repo", 99, "repo", applies=_always, run=_ok)
    monkeypatch.setattr(core_actions, "ACTIONS", [*core_actions.ACTIONS, fake_repo])

    def button(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        setting: RepoSetting,
        repo: RepoName,
        value: Any,
        engine: HubEngineLike,
        run_action: RunAction,
        disabled: bool,
    ) -> QWidget:
        del setting, value, engine, disabled
        widget = QPushButton("Go")
        # pylint: disable-next=no-member  # inherited Qt signal
        widget.clicked.connect(lambda: run_action("fake_repo", None, repo))
        return widget

    monkeypatch.setattr(settings_ui, "REPO_SETTINGS", [_setting("go", "button")])
    monkeypatch.setitem(repo_dialog.WIDGET_KINDS, "button", button)
    window, dialog = open_dialog(
        _payload(), results={"fake_repo": ActionResult(ok=True)}
    )
    qtbot.mouseClick(dialog.widgets[(B, "go")], Qt.MouseButton.LeftButton)
    assert window.engine.runner.calls[-1] == ("fake_repo", None, B)
