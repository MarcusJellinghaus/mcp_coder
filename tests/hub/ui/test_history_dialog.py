"""History dialog: the ``history`` UI handler, one dialog per issue."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.history import BuildEntry, HistoryPayload, StatusChange
from mcp_coder.hub.core.results import ActionResult
from mcp_coder.jenkins_operations.models import BuildInfo
from tests.hub.builders import DEFAULT_REPO, make_row, make_snapshot
from tests.hub.conftest import FakeActionRunner, FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

KEY = (DEFAULT_REPO, 1)
AT = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)
CONSOLE = "https://jenkins/job/Executor/7/console"
NOTE = "searched the newest 100 builds of Windows-Agents/Executor"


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


def _payload() -> HistoryPayload:
    entries = (
        StatusChange(AT, "status-02:awaiting-planning", "status-03:planning", "bob"),
        BuildEntry(_build(), "implement"),
    )
    return HistoryPayload(entries, None, None, NOTE)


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


def _window(qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path) -> Any:
    from PySide6.QtCore import QModelIndex

    engine = FakeEngine(
        [make_snapshot(rows=[make_row()])],
        FakeActionRunner({"history": ActionResult(ok=True, payload=_payload())}),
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
    text = dialog.browser.toPlainText()
    assert "status-02:awaiting-planning → status-03:planning  by bob" in text
    assert "implement #7  2 min  success" in text
    assert NOTE in text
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
        ok=True, payload=HistoryPayload((), "boom", None, NOTE)
    )
    _trigger_history(window)
    qtbot.waitUntil(
        lambda: "GitHub: boom" in DIALOGS[KEY].browser.toPlainText(), timeout=2000
    )
    assert DIALOGS[KEY] is first
    assert len(DIALOGS) == 1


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
        ok=True, payload=HistoryPayload((), "boom", None, NOTE)
    )
    _trigger_history(window)
    qtbot.waitUntil(
        lambda: "GitHub: boom" in DIALOGS[KEY].browser.toPlainText(), timeout=2000
    )

    assert DIALOGS[KEY] is dialog
    assert not dialog.windowState() & Qt.WindowState.WindowMinimized
    assert dialog.isVisible()


def test_both_parts_failing_show_both_reasons(qtbot: Any, tmp_path: Path) -> None:
    from mcp_coder.hub.ui.history_dialog import DIALOGS, open_history_dialog

    del qtbot
    payload = HistoryPayload((), "gh reason", "jk reason", None)
    open_history_dialog(
        ActionResult(ok=True, payload=payload), KEY, None, _engine(tmp_path), _no_run
    )

    text = DIALOGS[KEY].browser.toPlainText()
    assert "GitHub: gh reason" in text
    assert "Jenkins: jk reason" in text
    assert "no history" not in text


def test_empty_history_says_so(qtbot: Any, tmp_path: Path) -> None:
    from mcp_coder.hub.ui.history_dialog import DIALOGS, open_history_dialog

    del qtbot
    payload = HistoryPayload((), None, None, NOTE)
    open_history_dialog(
        ActionResult(ok=True, payload=payload), KEY, None, _engine(tmp_path), _no_run
    )

    assert "no history" in DIALOGS[KEY].browser.toPlainText()


def test_history_html_escapes_text() -> None:
    from mcp_coder.hub.ui.history_dialog import history_html

    html = history_html(HistoryPayload((), "<b>x</b>", None, None))
    assert "&lt;b&gt;x&lt;/b&gt;" in html
    assert "<b>x</b>" not in html


def test_build_line_links_the_console(tmp_path: Path) -> None:
    from mcp_coder.hub.ui.history_dialog import history_html

    del tmp_path
    assert f'<a href="{CONSOLE}">console</a>' in history_html(_payload())


def test_console_link_opens_with_the_desktop(
    qtbot: Any, opened_urls: list[Any], tmp_path: Path
) -> None:
    from PySide6.QtCore import QUrl

    from mcp_coder.hub.ui.history_dialog import DIALOGS, open_history_dialog

    del qtbot
    open_history_dialog(
        ActionResult(ok=True, payload=_payload()),
        KEY,
        None,
        _engine(tmp_path),
        _no_run,
    )
    DIALOGS[KEY].browser.anchorClicked.emit(QUrl(CONSOLE))

    assert opened_urls == [QUrl(CONSOLE)]


def test_failed_result_opens_nothing(qtbot: Any, tmp_path: Path) -> None:
    from mcp_coder.hub.ui.history_dialog import DIALOGS, open_history_dialog

    del qtbot
    open_history_dialog(
        ActionResult(ok=False, message="x"), KEY, None, _engine(tmp_path), _no_run
    )

    assert not DIALOGS


def test_ok_result_without_payload_raises(qtbot: Any, tmp_path: Path) -> None:
    from mcp_coder.hub.ui.history_dialog import open_history_dialog

    del qtbot
    with pytest.raises(TypeError):
        open_history_dialog(
            ActionResult(ok=True), KEY, None, _engine(tmp_path), _no_run
        )


def test_closed_dialog_is_forgotten(qtbot: Any, tmp_path: Path) -> None:
    from mcp_coder.hub.ui.history_dialog import DIALOGS, open_history_dialog

    open_history_dialog(
        ActionResult(ok=True, payload=_payload()),
        KEY,
        None,
        _engine(tmp_path),
        _no_run,
    )
    DIALOGS[KEY].close()

    qtbot.waitUntil(lambda: KEY not in DIALOGS, timeout=2000)


def test_new_dialog_is_not_parented_to_another_history_dialog(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from PySide6.QtWidgets import QApplication, QWidget

    from mcp_coder.hub.ui.history_dialog import DIALOGS, open_history_dialog

    main = QWidget()
    active: list[Any] = [main]
    monkeypatch.setattr(QApplication, "activeWindow", staticmethod(lambda: active[0]))
    result = ActionResult(ok=True, payload=_payload())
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
