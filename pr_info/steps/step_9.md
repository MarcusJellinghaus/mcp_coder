# Step 9 — Security alerts dialog, View menu entry, UI handler

## LLM prompt
Read `pr_info/steps/summary.md` (section "Hub", dialog) and this file. Implement step 9
only: the Qt dialog "Security alerts" that shows step 7's payload, its Refresh button,
the View → "Security alerts…" menu entry and the `UI_ACTIONS` handler. Tests first.
One commit.

## WHERE
- `src/mcp_coder/hub/ui/security_alerts_dialog.py` (new)
- `src/mcp_coder/hub/ui/extensions/__init__.py` — `UI_ACTIONS["security_alerts_dialog"]
  = open_security_alerts_dialog`
- `src/mcp_coder/hub/core/ui_registry.py` — `MenuEntry("View", "security_alerts",
  "Security alerts…", 47, "security_alerts_dialog")` after `extra_labels` (View's last
  entry stays "Reset layout", added by the main window)
- `tests/hub/ui/test_security_alerts_dialog.py` (new)
- `tests/hub/core/test_ui_registry.py::test_menu_entries_registered`
- Docs: `docs/hub/requirements.md` (footer segment, dialog, fetch timing)

## WHAT
```python
COLUMNS = ("Repo", "Kind", "Severity", "Title", "Link")
_URL_ROLE = Qt.ItemDataRole.UserRole
_DIALOG: SecurityAlertsDialog | None = None     # the one open dialog; tests reset it

class _SeverityItem(QTableWidgetItem):
    def __lt__(self, other: QTableWidgetItem) -> bool   # by severity_rank(text)

class SecurityAlertsDialog(QDialog):
    refreshed = Signal(object)          # RefreshOutcome; queued connection
    def __init__(self, engine: HubEngineLike, run_action: RunAction,
                 parent: QWidget | None = None) -> None
    def set_payload(self, payload: SecurityAlertsPayload) -> None
    def _apply_filter(self, text: str) -> None
    def _refresh(self) -> None
    def _refresh_done(self, f: Future[RefreshOutcome]) -> None   # any thread
    def _on_refreshed(self, outcome: RefreshOutcome) -> None
    def _apply_zoom(self, level: float) -> None

def open_security_alerts_dialog(result, key, repo, engine, run_action) -> None
```

## HOW
- Window title "Security alerts" (no ellipsis); non-modal, `WA_DeleteOnClose`; parent
  `QApplication.activeWindow()`, `keep_until_finished` when none (as History).
- Table: `QTableWidget`, `setSortingEnabled(True)` after filling (disable while filling);
  severity column uses `_SeverityItem`; URL stored in `_URL_ROLE` of every cell of the
  row, tooltip = row tooltip; `itemDoubleClicked` opens the URL with
  `QDesktopServices.openUrl`.
- Filter: one `QLineEdit`; `setRowHidden(r, needle not in any cell text casefolded)`.
- Status label: `refresh failed: rate-limit pause` after a `PAUSED` outcome, else
  `refresh failed: <payload.refresh_error>` when set, else hidden. The stored outcome
  (`self._outcome`) applies only to the `set_payload` that follows its refresh:
  `set_payload` reads it and then resets it to `None`, so a later open without a refresh
  (footer click or View menu) reusing `_DIALOG` no longer shows the old outcome.
- Refresh: button disabled while running; `engine.refresh(SOURCE_NAME, full=True)`;
  `future.add_done_callback(self._refresh_done)` — a bound method whose body is
  `with suppress(RuntimeError): self.refreshed.emit(f.result())` (the dialog may be
  deleted; emitting from the engine thread then raises nothing). The `suppress` wraps
  only the emit inside the callback, never the `add_done_callback` call. `refreshed` is connected with
  `Qt.ConnectionType.QueuedConnection`, so `_on_refreshed` runs on the UI thread (same
  mechanism as `BuildTimelineDialog.loaded`). `_on_refreshed` stores the outcome,
  re-enables the button and calls `run_action(ACTION_ID, None, None)`; the handler then
  reuses `_DIALOG`.
- Zoom: `follow_zoom(self, self._apply_zoom)`; `_apply_zoom` = `set_zoomed_font` +
  `resizeColumnsToContents()` (as History).
- Handler: ignore non-ok results; `TypeError` when the payload is not a
  `SecurityAlertsPayload`; create or reuse `_DIALOG`, `set_payload`, un-minimize, show,
  raise, activate.

## ALGORITHM
```
open handler: dialog = _DIALOG or new dialog (finished/destroyed → _DIALOG = None)
set_payload: sorting off; setRowCount(len(rows)); fill 5 cells per row; sorting on
             _apply_filter(current text); update status label from self._outcome and
             payload.refresh_error; self._outcome = None; resizeColumnsToContents
_refresh: button off; status "refreshing…"; future = engine.refresh(..., full=True)
_on_refreshed(outcome): self._outcome = outcome; button on; run_action(ACTION_ID, None, None)
```

## DATA
Rows come from `SecurityAlertsPayload.rows` (step 7) unchanged.

## Tests (write first, pytest-qt, offscreen)
- Payload rows appear; sorting by Severity puts `critical` before `high` before `low`.
- Filter text hides non-matching rows.
- Double-click a row with a URL opens it (`opened_urls` fixture); a row without URL
  opens nothing.
- Second handler call reuses the open dialog.
- Refresh calls `engine.refresh("repo_alerts", full=True)`; when the future resolves,
  `run_action` is called with `security_alerts_dialog`.
- `PAUSED` outcome → `refresh failed: rate-limit pause`; payload `refresh_error` →
  `refresh failed: <text>`.
- After a `PAUSED` refresh, reopening the dialog without a refresh (handler call with a
  payload without `refresh_error`) reuses `_DIALOG` and no longer shows
  `refresh failed: rate-limit pause`.
- Done callback on a deleted dialog (emit raises `RuntimeError`) raises nothing.
- Menu entries test lists the new View entry.
