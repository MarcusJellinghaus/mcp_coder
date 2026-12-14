"""History dialog: the ``history`` UI handler, one tree dialog per issue."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.results import ActionResult
from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.services.issue_timeline.render import (
    NO_COMMENTS_NOTE,
    TableRow,
    timeline_text,
)
from mcp_coder.services.issue_timeline.timeline import (
    BuildEntry,
    CommentEntry,
    IssueTimeline,
    Period,
)
from tests.hub.builders import DEFAULT_REPO, make_row, make_snapshot
from tests.hub.fakes import FakeActionRunner, FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

KEY = (DEFAULT_REPO, 1)
AT = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)
NOW = AT + timedelta(hours=1)
CONSOLE = "https://jenkins/job/Executor/7/console"
NOTE = "searched the newest 100 builds of Windows-Agents/Executor"
CELLS = ("2026-03-01 12:00", "", "", "", "details")


def _build() -> BuildInfo:
    return BuildInfo(
        job_path="Windows-Agents/Executor",
        folder="Windows-Agents",
        job_name="Executor",
        number=7,
        status="success",
        timestamp=AT,
        duration_ms=120_000,
        url="https://jenkins/job/Executor/7/",
    )


def _timeline(
    rows: tuple[Any, ...] | None = None,
    github_error: str | None = None,
    jenkins_error: str | None = None,
    jenkins_note: str | None = NOTE,
) -> IssueTimeline:
    if rows is None:
        period = Period(
            start=AT,
            label="status-03:planning",
            from_label="status-02:awaiting-planning",
            role="coordinator",
            actor="bob",
            duration=timedelta(minutes=30),
            builds=(BuildEntry(_build(), "implement"),),
        )
        rows = (period,)
    return IssueTimeline(rows, NOW, github_error, jenkins_error, jenkins_note)


@pytest.fixture(autouse=True, name="_clear_dialogs")
def fixture_clear_dialogs() -> Iterator[None]:
    """Start and end every test with no open history dialog."""
    from mcp_coder.hub.ui import history_dialog

    history_dialog.DIALOGS.clear()
    yield
    for dialog in list(history_dialog.DIALOGS.values()):
        dialog.close()
    history_dialog.DIALOGS.clear()


def _no_run(action_id: str, key: Any, repo: Any) -> None:
    del action_id, key, repo


def _engine(tmp_path: Path) -> FakeEngine:
    return FakeEngine(settings_path=tmp_path / "hub.json")


def _open(tmp_path: Path, timeline: IssueTimeline) -> Any:
    from mcp_coder.hub.ui.history_dialog import DIALOGS, open_history_dialog

    open_history_dialog(
        ActionResult(ok=True, payload=timeline), KEY, None, _engine(tmp_path), _no_run
    )
    return DIALOGS[KEY]


def _window(qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path) -> Any:
    from PySide6.QtCore import QModelIndex

    engine = FakeEngine(
        [make_snapshot(rows=[make_row()])],
        FakeActionRunner({"history": ActionResult(ok=True, payload=_timeline())}),
        settings_path=tmp_path / "hub.json",
    )
    window = make_hub_window(engine)
    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.rowCount(QModelIndex()) == 1, timeout=2000)
    return window


def _trigger_history(window: Any) -> None:
    menu = window.row_menu(window.model.index(0, 0))
    entry = next(a for a in menu.actions() if a.text() == "History")
    entry.trigger()


def test_history_entry_opens_a_non_modal_dialog(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from mcp_coder.hub.ui.history_dialog import DIALOGS

    window = _window(qtbot, make_hub_window, tmp_path)
    _trigger_history(window)
    qtbot.waitUntil(lambda: KEY in DIALOGS, timeout=2000)

    dialog = DIALOGS[KEY]
    assert not dialog.isModal()
    assert dialog.tree.topLevelItemCount() == 1
    item = dialog.tree.topLevelItem(0)
    assert item.text(4) == "status-02:awaiting-planning → status-03:planning"
    assert item.text(3) == "coordinator"
    assert item.childCount() == 1
    assert item.child(0).text(4) == "implement #7  success"
    assert not item.isExpanded()
    assert dialog.notes.text() == f"{NOTE}\n{NO_COMMENTS_NOTE}"
    assert window.engine.runner.calls == [("history", KEY, None)]


def test_running_again_replaces_the_content_of_the_same_dialog(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from mcp_coder.hub.ui.history_dialog import DIALOGS

    window = _window(qtbot, make_hub_window, tmp_path)
    _trigger_history(window)
    qtbot.waitUntil(lambda: KEY in DIALOGS, timeout=2000)
    first = DIALOGS[KEY]

    window.engine.runner.results["history"] = ActionResult(
        ok=True, payload=_timeline(rows=(), github_error="boom")
    )
    _trigger_history(window)
    qtbot.waitUntil(lambda: "GitHub: boom" in DIALOGS[KEY].notes.text(), timeout=2000)
    assert DIALOGS[KEY] is first
    assert len(DIALOGS) == 1
    assert first.tree.topLevelItemCount() == 0


def test_running_again_restores_a_minimized_dialog(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from PySide6.QtCore import Qt

    from mcp_coder.hub.ui.history_dialog import DIALOGS

    window = _window(qtbot, make_hub_window, tmp_path)
    _trigger_history(window)
    qtbot.waitUntil(lambda: KEY in DIALOGS, timeout=2000)
    dialog = DIALOGS[KEY]
    dialog.setWindowState(dialog.windowState() | Qt.WindowState.WindowMinimized)
    assert dialog.windowState() & Qt.WindowState.WindowMinimized

    window.engine.runner.results["history"] = ActionResult(
        ok=True, payload=_timeline(rows=(), github_error="boom")
    )
    _trigger_history(window)
    qtbot.waitUntil(lambda: "GitHub: boom" in DIALOGS[KEY].notes.text(), timeout=2000)

    assert DIALOGS[KEY] is dialog
    assert not dialog.windowState() & Qt.WindowState.WindowMinimized
    assert dialog.isVisible()


def test_both_parts_failing_show_both_reasons(qtbot: Any, tmp_path: Path) -> None:
    del qtbot
    dialog = _open(
        tmp_path,
        _timeline(rows=(), github_error="gh reason", jenkins_error="jk reason"),
    )

    text = dialog.notes.text()
    assert "GitHub: gh reason" in text
    assert "Jenkins: jk reason" in text
    assert "no history" not in text
    assert not dialog.notes.isHidden()


def test_empty_history_says_so(qtbot: Any, tmp_path: Path) -> None:
    del qtbot
    dialog = _open(tmp_path, _timeline(rows=()))

    assert "no history" in dialog.notes.text()


def test_notes_are_hidden_when_there_is_nothing_to_note(
    qtbot: Any, tmp_path: Path
) -> None:
    del qtbot
    comment = CommentEntry(AT, "alice", "hello", "https://github.com/c/1", True)
    dialog = _open(tmp_path, _timeline(rows=(comment,), jenkins_note=None))

    assert dialog.notes.isHidden()


def test_double_clicking_a_build_opens_its_console(
    qtbot: Any, opened_urls: list[Any], tmp_path: Path
) -> None:
    from PySide6.QtCore import QUrl

    del qtbot
    dialog = _open(tmp_path, _timeline())
    period = dialog.tree.topLevelItem(0)
    dialog.tree.itemDoubleClicked.emit(period, 0)
    assert not opened_urls

    dialog.tree.itemDoubleClicked.emit(period.child(0), 0)

    assert opened_urls == [QUrl(CONSOLE)]


def test_copy_as_text_puts_the_timeline_text_on_the_clipboard(
    qtbot: Any, tmp_path: Path
) -> None:
    from PySide6.QtWidgets import QApplication, QPushButton

    del qtbot
    timeline = _timeline()
    dialog = _open(tmp_path, timeline)
    button = next(
        b for b in dialog.findChildren(QPushButton) if b.text() == "Copy as text"
    )

    button.click()

    assert QApplication.clipboard().text() == timeline_text(timeline)


def test_tooltip_is_escaped(qtbot: Any) -> None:
    from mcp_coder.hub.ui.history_dialog import _item

    del qtbot
    item = _item(TableRow(CELLS, "<b>x</b>", None))

    for column in range(5):
        assert item.toolTip(column) == "<qt>&lt;b&gt;x&lt;/b&gt;"


def test_multi_line_tooltip_keeps_its_line_breaks(qtbot: Any) -> None:
    from mcp_coder.hub.ui.history_dialog import _item

    del qtbot
    assert _item(TableRow(CELLS, "a\nb", None)).toolTip(0) == "<qt>a<br>b"


def test_failed_result_opens_nothing(qtbot: Any, tmp_path: Path) -> None:
    from mcp_coder.hub.ui.history_dialog import DIALOGS, open_history_dialog

    del qtbot
    open_history_dialog(
        ActionResult(ok=False, message="x"), KEY, None, _engine(tmp_path), _no_run
    )

    assert not DIALOGS


def test_ok_result_without_timeline_raises(qtbot: Any, tmp_path: Path) -> None:
    from mcp_coder.hub.ui.history_dialog import open_history_dialog

    del qtbot
    with pytest.raises(TypeError):
        open_history_dialog(
            ActionResult(ok=True), KEY, None, _engine(tmp_path), _no_run
        )


def test_closed_dialog_is_forgotten(qtbot: Any, tmp_path: Path) -> None:
    from mcp_coder.hub.ui.history_dialog import DIALOGS

    _open(tmp_path, _timeline()).close()

    qtbot.waitUntil(lambda: KEY not in DIALOGS, timeout=2000)


def test_new_dialog_is_not_parented_to_another_history_dialog(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from PySide6.QtWidgets import QApplication, QWidget

    from mcp_coder.hub.ui.history_dialog import DIALOGS, open_history_dialog

    main = QWidget()
    active: list[Any] = [main]
    monkeypatch.setattr(QApplication, "activeWindow", staticmethod(lambda: active[0]))
    result = ActionResult(ok=True, payload=_timeline())
    open_history_dialog(result, KEY, None, _engine(tmp_path), _no_run)
    first = DIALOGS[KEY]
    other = (DEFAULT_REPO, 2)

    active[0] = first
    open_history_dialog(result, other, None, _engine(tmp_path), _no_run)
    second = DIALOGS[other]

    assert second.parentWidget() is not first
    assert second.parentWidget() is main
    first.close()
    qtbot.waitUntil(lambda: KEY not in DIALOGS, timeout=2000)
    assert DIALOGS.get(other) is second
    assert second.isVisible()
    second.close()
    qtbot.waitUntil(lambda: other not in DIALOGS, timeout=2000)
