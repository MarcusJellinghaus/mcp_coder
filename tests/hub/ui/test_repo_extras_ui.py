"""Repo dialog extras: GitHub link, chores list, chore label, Verify, Open session."""

from __future__ import annotations

import json
import threading
import webbrowser
from collections.abc import Callable, Iterator
from concurrent.futures import Future
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core import settings_ui
from mcp_coder.hub.core.actions import repo_extras
from mcp_coder.hub.core.actions.menu import ReposPayload
from mcp_coder.hub.core.cycles import bot_config
from mcp_coder.hub.core.model import RepoName
from mcp_coder.hub.core.results import ActionResult
from tests.hub.builders import make_issue, make_snapshot
from tests.hub.conftest import FakeActionRunner, FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

A = RepoName("a")
B = RepoName("b")
EXTRAS = ("github", "chores", "chore_label", "verify_repo", "open_repo_session")
_NO_WORKSPACE = "workspace_base not configured"


def _unset(
    keys: list[tuple[str, str, str | None]],
) -> dict[tuple[str, str], Any]:
    return {(section, key): None for section, key, _env in keys}


def _repo_urls(
    keys: list[tuple[str, str, str | None]],
) -> dict[tuple[str, str], Any]:
    """``repo_url`` = ``https://github.com/owner/<section name>``, else unset."""
    return {
        (section, key): (
            f"https://github.com/owner/{section.rsplit('.', 1)[-1]}"
            if key == "repo_url"
            else None
        )
        for section, key, _env in keys
    }


@pytest.fixture(autouse=True)
def _config(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Repo URLs per repo, no ``local_path``, a ``workspace_base`` in ``tmp_path``."""
    monkeypatch.setattr(bot_config, "load_repo_config", lambda repo: {"repo": repo})
    monkeypatch.setattr(bot_config, "validate_repo_config", lambda repo, cfg: None)
    monkeypatch.setattr(settings_ui, "get_config_values", _repo_urls)
    monkeypatch.setattr(repo_extras, "get_config_values", _unset)
    monkeypatch.setattr(
        repo_extras,
        "load_vscodeclaude_config",
        lambda: {"workspace_base": str(tmp_path / "ws"), "max_sessions": 3},
    )


@pytest.fixture(name="opened_urls")
def fixture_opened_urls(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """URLs passed to ``webbrowser.open``; the dialog looks it up per call."""
    opened: list[str] = []
    monkeypatch.setattr(webbrowser, "open", opened.append)
    return opened


def _chore_issues() -> dict[tuple[str, int], Any]:
    return {
        ("owner/a", 2): make_issue(
            2, repo="owner/a", labels=["chores", "status-01:created"], title="Tidy"
        ),
        ("owner/a", 1): make_issue(1, repo="owner/a", labels=["chores"], title="Sweep"),
        ("owner/a", 3): make_issue(3, repo="owner/a", labels=["bug"]),
        ("owner/b", 4): make_issue(4, repo="owner/b", labels=["chores"]),
    }


def _payload(no_launch: bool = False) -> ReposPayload:
    return ReposPayload(
        repos=(A, B),
        no_launch=no_launch,
        snapshot=make_snapshot(issues=_chore_issues()),
    )


def _top_level(kind: type, title: str | None = None) -> list[Any]:
    from PySide6.QtWidgets import QApplication

    return [
        widget
        for widget in QApplication.topLevelWidgets()
        if isinstance(widget, kind)
        and widget.isVisible()
        and (title is None or widget.windowTitle() == title)
    ]


def _repo_dialogs() -> list[Any]:
    from mcp_coder.hub.ui.repo_dialog import RepoDialog

    return _top_level(RepoDialog)


@pytest.fixture(name="open_dialog")
def fixture_open_dialog(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> Iterator[Callable[..., tuple[Any, Any]]]:
    """Return ``open(payload, engine=None) -> (window, dialog)`` via Settings → Repos…."""

    def open_(
        payload: ReposPayload, engine: FakeEngine | None = None
    ) -> tuple[Any, Any]:
        if engine is None:
            engine = FakeEngine(settings_path=tmp_path / "hub.json")
        engine.runner = FakeActionRunner(
            {
                "repos": ActionResult(ok=True, payload=payload),
                "verify_repo": ActionResult(ok=True),
                "open_repo_session": ActionResult(ok=True),
            }
        )
        window = make_hub_window(engine)
        entry = next(
            a for a in window.menu("Settings").actions() if a.text() == "Repos…"
        )
        entry.trigger()
        qtbot.waitUntil(lambda: len(_repo_dialogs()) == 1, timeout=2000)
        return window, _repo_dialogs()[0]

    yield open_
    from PySide6.QtWidgets import QDialog

    for dialog in _top_level(QDialog):
        dialog.close()


def test_dialog_shows_the_extras_and_the_chores_list(
    qtbot: Any,
    open_dialog: Callable[..., tuple[Any, Any]],
    opened_urls: list[str],
) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QDialog, QLabel, QLineEdit, QListWidget, QPushButton

    window, dialog = open_dialog(_payload())
    for repo in (A, B):
        for setting_id in EXTRAS:
            assert (repo, setting_id) in dialog.widgets

    github = dialog.widgets[(A, "github")]
    assert isinstance(github, QLabel)
    assert github.text() == '<a href="https://github.com/owner/a">a</a>'
    assert dialog.table.cellWidget(0, 0) is github
    assert isinstance(dialog.widgets[(A, "chore_label")], QLineEdit)
    assert dialog.widgets[(A, "chore_label")].text() == "chores"
    assert isinstance(dialog.widgets[(A, "verify_repo")], QPushButton)

    chores = dialog.widgets[(A, "chores")]
    assert chores.text() == "Chores (2)"
    assert dialog.widgets[(B, "chores")].text() == "Chores (1)"
    qtbot.mouseClick(chores, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: len(_top_level(QDialog, "Chores – a")) == 1, timeout=2000)
    chores_dialog = _top_level(QDialog, "Chores – a")[0]
    assert not chores_dialog.isModal()
    items = chores_dialog.findChild(QListWidget)
    assert [items.item(i).text() for i in range(items.count())] == [
        "#1  Sweep",
        "#2  Tidy  [status-01:created]",
    ]

    items.itemDoubleClicked.emit(items.item(1))
    assert opened_urls == ["https://github.com/owner/a/issues/2"]
    assert window.engine.runner.calls == [("repos", None, None)]


def test_link_activation_opens_the_browser_without_an_action(
    open_dialog: Callable[..., tuple[Any, Any]], opened_urls: list[str]
) -> None:
    window, dialog = open_dialog(_payload())
    dialog.widgets[(B, "github")].linkActivated.emit("https://github.com/owner/b")
    assert opened_urls == ["https://github.com/owner/b"]
    assert window.engine.runner.calls == [("repos", None, None)]


def test_link_without_url_is_the_plain_repo_name(
    open_dialog: Callable[..., tuple[Any, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    from PySide6.QtCore import Qt

    monkeypatch.setattr(settings_ui, "get_config_values", _unset)
    _window, dialog = open_dialog(_payload())
    github = dialog.widgets[(A, "github")]
    assert github.text() == "a"
    assert github.textFormat() == Qt.TextFormat.PlainText


def test_no_url_column(open_dialog: Callable[..., tuple[Any, Any]]) -> None:
    _window, dialog = open_dialog(_payload())
    table = dialog.table
    texts = [table.horizontalHeaderItem(c).text() for c in range(table.columnCount())]
    assert "GitHub" not in texts
    assert texts.count("Repo") == 1


def test_chores_is_a_disabled_dash_when_show_is_off(
    open_dialog: Callable[..., tuple[Any, Any]], tmp_path: Path
) -> None:
    engine = FakeEngine(settings_path=tmp_path / "show_off_hub.json")
    engine.settings.update("repos.a.show", lambda _old: False, notify=False)
    _window, dialog = open_dialog(_payload(), engine=engine)
    chores_a = dialog.widgets[(A, "chores")]
    assert chores_a.text() == "–"
    assert not chores_a.isEnabled()
    assert dialog.widgets[(B, "chores")].isEnabled()


def test_chore_label_edit_writes_hub_json(
    open_dialog: Callable[..., tuple[Any, Any]], tmp_path: Path
) -> None:
    path = tmp_path / "label_hub.json"
    engine = FakeEngine(settings_path=path)
    changes: list[tuple[str, Any, Any]] = []
    engine.settings.set_on_change(lambda *change: changes.append(change))
    _window, dialog = open_dialog(_payload(), engine=engine)
    edit = dialog.widgets[(A, "chore_label")]

    edit.editingFinished.emit()
    assert changes == []
    assert not path.exists() or "repo_extras" not in json.loads(path.read_text())

    edit.setText("  housekeeping ")
    edit.editingFinished.emit()
    assert engine.settings.get("repo_extras.a.chore_label") == "housekeeping"
    assert changes == [("repo_extras.a.chore_label", None, "housekeeping")]

    edit.editingFinished.emit()
    assert len(changes) == 1


@pytest.mark.parametrize("setting_id", ["verify_repo", "open_repo_session"])
def test_buttons_send_their_repo_action(
    qtbot: Any, open_dialog: Callable[..., tuple[Any, Any]], setting_id: str
) -> None:
    from PySide6.QtCore import Qt

    window, dialog = open_dialog(_payload())
    button = dialog.widgets[(A, setting_id)]
    assert button.isEnabled()
    qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
    assert window.engine.runner.calls[-1] == (setting_id, None, A)


def test_no_launch_disables_open_session_only(
    open_dialog: Callable[..., tuple[Any, Any]],
) -> None:
    _window, dialog = open_dialog(_payload(no_launch=True))
    for repo in (A, B):
        session = dialog.widgets[(repo, "open_repo_session")]
        assert not session.isEnabled()
        assert session.toolTip() == settings_ui.OPEN_REPO_SESSION.tooltip
        assert dialog.widgets[(repo, "verify_repo")].isEnabled()
        assert dialog.widgets[(repo, "chore_label")].isEnabled()


def test_disabled_reason_disables_the_buttons(
    open_dialog: Callable[..., tuple[Any, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_workspace() -> Any:
        raise ValueError(_NO_WORKSPACE)

    monkeypatch.setattr(repo_extras, "load_vscodeclaude_config", no_workspace)
    _window, dialog = open_dialog(_payload())
    for setting_id in ("verify_repo", "open_repo_session"):
        button = dialog.widgets[(A, setting_id)]
        assert not button.isEnabled()
        assert button.toolTip() == _NO_WORKSPACE


class _GatedRunner(FakeActionRunner):
    """Holds ``verify_repo`` on ``gate``; the repo stays busy until it is set."""

    def __init__(self, gate: threading.Event) -> None:
        super().__init__({"verify_repo": ActionResult(ok=True)})
        self.gate = gate
        self.busy: set[RepoName] = set()

    def run(
        self,
        action_id: str,
        key: tuple[str, int] | None = None,
        repo: RepoName | None = None,
    ) -> Future[ActionResult]:
        """Hold ``verify_repo`` on a worker until ``gate`` is set; others resolve."""
        if action_id != "verify_repo" or repo is None:
            return super().run(action_id, key, repo)
        self.calls.append((action_id, key, repo))
        future: Future[ActionResult] = Future()
        self.busy.add(repo)

        def finish() -> None:
            self.gate.wait()
            self.busy.discard(repo)
            future.set_result(ActionResult(ok=True))

        threading.Thread(target=finish, daemon=True).start()
        return future


def test_link_and_chores_work_while_verify_holds_the_repo(
    qtbot: Any,
    open_dialog: Callable[..., tuple[Any, Any]],
    opened_urls: list[str],
) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QDialog

    window, dialog = open_dialog(_payload())
    gate = threading.Event()
    runner = _GatedRunner(gate)
    window.engine.runner = runner
    try:
        qtbot.mouseClick(dialog.widgets[(A, "verify_repo")], Qt.MouseButton.LeftButton)
        assert runner.busy == {A}

        github = dialog.widgets[(A, "github")]
        assert github.isEnabled()
        github.linkActivated.emit("https://github.com/owner/a")
        assert opened_urls == ["https://github.com/owner/a"]

        chores = dialog.widgets[(A, "chores")]
        assert chores.isEnabled()
        qtbot.mouseClick(chores, Qt.MouseButton.LeftButton)
        qtbot.waitUntil(
            lambda: len(_top_level(QDialog, "Chores – a")) == 1, timeout=2000
        )

        assert runner.busy == {A}
        assert runner.calls == [("verify_repo", None, A)]
    finally:
        gate.set()
    qtbot.waitUntil(lambda: not runner.busy, timeout=2000)


def test_verify_repo_shows_the_verify_output() -> None:
    from mcp_coder.hub.ui import extensions
    from mcp_coder.hub.ui.text_dialog import show_verify_output

    assert extensions.UI_ACTIONS["verify_repo"] is show_verify_output
