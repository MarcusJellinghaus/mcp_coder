"""Tests for the Security alerts dialog and its ``UI_ACTIONS`` handler."""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import Future
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.actions.security_alerts import AlertRow, SecurityAlertsPayload
from mcp_coder.hub.core.engine_futures import resolved
from mcp_coder.hub.core.results import ActionResult, RefreshOutcome
from tests.hub.fakes import FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

URL = "https://github.com/owner/repo/security/dependabot/1"


def _row(
    title: str, *, severity: str = "", url: str = "", kind: str = "Dependabot"
) -> AlertRow:
    tooltip = f"{title}\n{url}" if url else title
    return AlertRow("repo (checked 10:00)", kind, severity, title, url, tooltip)


ROWS = (
    _row("lodash", severity="low", url=URL),
    _row("requests", severity="critical"),
    _row("urllib3", severity="high", kind="code scanning"),
)


def _payload(
    rows: tuple[AlertRow, ...] = ROWS, refresh_error: str | None = None
) -> SecurityAlertsPayload:
    return SecurityAlertsPayload(rows=rows, refresh_error=refresh_error)


@pytest.fixture(autouse=True, name="_clear_dialog")
def fixture_clear_dialog(qtbot: Any) -> Iterator[None]:
    """Start and end every test with no open Security alerts dialog."""
    del qtbot
    from mcp_coder.hub.ui import security_alerts_dialog

    security_alerts_dialog._DIALOG = None  # pylint: disable=protected-access
    yield
    dialog = security_alerts_dialog._DIALOG  # pylint: disable=protected-access
    if dialog is not None:
        dialog.close()
    security_alerts_dialog._DIALOG = None  # pylint: disable=protected-access


class _Runs:
    """``RunAction`` recording its calls."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, Any, Any]] = []

    def __call__(self, action_id: str, key: Any, repo: Any) -> None:
        self.calls.append((action_id, key, repo))


def _engine(tmp_path: Path) -> FakeEngine:
    return FakeEngine(settings_path=tmp_path / "hub.json")


def _open(
    engine: FakeEngine,
    payload: SecurityAlertsPayload | None = None,
    run_action: Any = None,
) -> Any:
    from mcp_coder.hub.ui import security_alerts_dialog

    security_alerts_dialog.open_security_alerts_dialog(
        ActionResult(ok=True, payload=payload or _payload()),
        None,
        None,
        engine,
        run_action or _Runs(),
    )
    return security_alerts_dialog._DIALOG  # pylint: disable=protected-access


def _column(dialog: Any, column: int) -> list[str]:
    table = dialog.table
    return [table.item(r, column).text() for r in range(table.rowCount())]


def _visible_titles(dialog: Any) -> list[str]:
    table = dialog.table
    return [
        table.item(r, 3).text()
        for r in range(table.rowCount())
        if not table.isRowHidden(r)
    ]


def test_payload_rows_appear_in_a_non_modal_dialog(tmp_path: Path) -> None:
    dialog = _open(_engine(tmp_path))

    assert dialog.windowTitle() == "Security alerts"
    assert not dialog.isModal()
    assert dialog.isVisible()
    assert dialog.table.rowCount() == 3
    assert sorted(_column(dialog, 3)) == ["lodash", "requests", "urllib3"]
    assert dialog.status.isHidden()


def test_sorting_by_severity_puts_critical_before_high_before_low(
    tmp_path: Path,
) -> None:
    from PySide6.QtCore import Qt

    dialog = _open(_engine(tmp_path))

    dialog.table.sortItems(2, Qt.SortOrder.AscendingOrder)

    assert _column(dialog, 2) == ["critical", "high", "low"]


def test_filter_hides_non_matching_rows(tmp_path: Path) -> None:
    dialog = _open(_engine(tmp_path))

    dialog.filter.setText("CODE SCAN")

    assert _visible_titles(dialog) == ["urllib3"]
    dialog.filter.setText("")
    assert len(_visible_titles(dialog)) == 3


def test_double_click_opens_the_rows_url(
    tmp_path: Path, opened_urls: list[Any]
) -> None:
    from PySide6.QtCore import QUrl

    dialog = _open(_engine(tmp_path))
    table = dialog.table
    rows = {table.item(r, 3).text(): r for r in range(table.rowCount())}

    # pylint: disable-next=no-member  # inherited Qt signal
    table.itemDoubleClicked.emit(table.item(rows["requests"], 0))
    assert not opened_urls

    # pylint: disable-next=no-member  # inherited Qt signal
    table.itemDoubleClicked.emit(table.item(rows["lodash"], 4))
    assert opened_urls == [QUrl(URL)]


def test_failed_result_opens_nothing(tmp_path: Path) -> None:
    from mcp_coder.hub.ui import security_alerts_dialog

    security_alerts_dialog.open_security_alerts_dialog(
        ActionResult(ok=False, message="no"), None, None, _engine(tmp_path), _Runs()
    )

    assert security_alerts_dialog._DIALOG is None  # pylint: disable=protected-access


def test_ok_result_without_payload_raises(tmp_path: Path) -> None:
    from mcp_coder.hub.ui import security_alerts_dialog

    with pytest.raises(TypeError):
        security_alerts_dialog.open_security_alerts_dialog(
            ActionResult(ok=True, payload="x"), None, None, _engine(tmp_path), _Runs()
        )


def test_second_handler_call_reuses_the_open_dialog(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    first = _open(engine)

    second = _open(engine, _payload(rows=ROWS[:1]))

    assert second is first
    assert second.table.rowCount() == 1


def test_refresh_reruns_the_action_when_the_future_resolves(
    qtbot: Any, tmp_path: Path
) -> None:
    engine = _engine(tmp_path)
    pending: Future[RefreshOutcome] = Future()
    engine.refresh_future = pending
    runs = _Runs()
    dialog = _open(engine, run_action=runs)

    dialog.refresh_button.click()

    assert engine.refreshes == [("repo_alerts", True)]
    assert not dialog.refresh_button.isEnabled()
    assert dialog.status.text() == "refreshing…"
    pending.set_result(RefreshOutcome.DONE)
    qtbot.waitUntil(lambda: bool(runs.calls), timeout=2000)
    assert runs.calls == [("security_alerts_dialog", None, None)]
    assert dialog.refresh_button.isEnabled()


def test_paused_refresh_shows_the_rate_limit_pause(qtbot: Any, tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    engine.refresh_future = resolved(RefreshOutcome.PAUSED)
    runs = _Runs()
    dialog = _open(engine, run_action=runs)

    dialog.refresh_button.click()
    qtbot.waitUntil(lambda: bool(runs.calls), timeout=2000)
    _open(engine, _payload(refresh_error="boom"), runs)

    assert not dialog.status.isHidden()
    assert dialog.status.text() == "refresh failed: rate-limit pause"


def test_error_refresh_without_fact_error_shows_refresh_failed(
    qtbot: Any, tmp_path: Path
) -> None:
    engine = _engine(tmp_path)
    engine.refresh_future = resolved(RefreshOutcome.ERROR)
    runs = _Runs()
    dialog = _open(engine, _payload(rows=()), runs)

    dialog.refresh_button.click()
    qtbot.waitUntil(lambda: bool(runs.calls), timeout=2000)
    _open(engine, _payload(rows=()), runs)

    assert not dialog.status.isHidden()
    assert dialog.status.text() == "refresh failed"


def test_not_read_payload_shows_the_not_read_note(tmp_path: Path) -> None:
    dialog = _open(
        _engine(tmp_path),
        SecurityAlertsPayload(rows=(), refresh_error=None, not_read=True),
    )

    assert dialog.table.rowCount() == 0
    assert not dialog.status.isHidden()
    assert dialog.status.text() == "alerts not read yet"


def test_failed_first_read_shows_failure_and_not_read_note(
    qtbot: Any, tmp_path: Path
) -> None:
    engine = _engine(tmp_path)
    engine.refresh_future = resolved(RefreshOutcome.ERROR)
    runs = _Runs()
    not_read = SecurityAlertsPayload(rows=(), refresh_error=None, not_read=True)
    dialog = _open(engine, not_read, runs)

    dialog.refresh_button.click()
    qtbot.waitUntil(lambda: bool(runs.calls), timeout=2000)
    _open(engine, not_read, runs)

    assert dialog.status.text() == "refresh failed; alerts not read yet"


def test_payload_refresh_error_is_shown(tmp_path: Path) -> None:
    dialog = _open(_engine(tmp_path), _payload(refresh_error="GitHub: 502"))

    assert not dialog.status.isHidden()
    assert dialog.status.text() == "refresh failed: GitHub: 502"


def test_reopening_without_a_refresh_drops_the_old_outcome(
    qtbot: Any, tmp_path: Path
) -> None:
    engine = _engine(tmp_path)
    engine.refresh_future = resolved(RefreshOutcome.PAUSED)
    runs = _Runs()
    dialog = _open(engine, run_action=runs)
    dialog.refresh_button.click()
    qtbot.waitUntil(lambda: bool(runs.calls), timeout=2000)
    _open(engine, run_action=runs)
    assert dialog.status.text() == "refresh failed: rate-limit pause"

    again = _open(engine, run_action=runs)

    assert again is dialog
    assert dialog.status.isHidden()


def test_done_callback_on_a_deleted_dialog_raises_nothing(tmp_path: Path) -> None:
    import shiboken6

    from mcp_coder.hub.ui.security_alerts_dialog import SecurityAlertsDialog

    dialog = SecurityAlertsDialog(_engine(tmp_path), _Runs())
    # pylint: disable-next=no-member  # compiled module, members invisible to pylint
    shiboken6.delete(dialog)

    dialog._refresh_done(  # pylint: disable=protected-access
        resolved(RefreshOutcome.DONE)
    )


def test_handler_is_registered() -> None:
    from mcp_coder.hub.ui import extensions
    from mcp_coder.hub.ui.security_alerts_dialog import open_security_alerts_dialog

    assert (
        extensions.UI_ACTIONS["security_alerts_dialog"] is open_security_alerts_dialog
    )
