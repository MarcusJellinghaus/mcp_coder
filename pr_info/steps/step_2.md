# Step 2 — Refresh button (⟳), F5 / Shift+F5, footer busy slot

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **this step only** (`pr_info/steps/step_2.md`).
> Step 1 (toggles as push buttons) is already committed. Write the tests first, then the
> implementation. Run format, mypy, ruff, the listed tests and finally the full unit suite; all
> must pass. Produce exactly one commit for this step.

## Precondition

`HubEngine.refresh(self, source: str | None = None, full: bool = False) ->
Future[RefreshOutcome]` exists in `src/mcp_coder/hub/core/engine.py`, and `QtSnapshotBridge`
has an `invoke` signal taking a callable (used in `hub/ui/window_actions.py`). If not, write one
line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/hub/ui/base.py` — `HubEngineLike.refresh`
- `src/mcp_coder/hub/ui/window_chrome.py` — refresh actions, button, menu
- `src/mcp_coder/hub/ui/main_window.py` — build order
- `src/mcp_coder/hub/ui/footer.py` — busy slot
- `src/mcp_coder/hub/core/ui_registry.py` — remove the two refresh `MenuEntry`s
- `src/mcp_coder/hub/core/actions/__init__.py` — remove `REFRESH`, `FULL_REFRESH`
- Delete `src/mcp_coder/hub/core/actions/refresh.py`, `tests/hub/core/actions/test_refresh.py`
- `docs/hub/architecture.md`
- Tests: `tests/hub/conftest.py`, `tests/hub/core/test_engine_sources.py`,
  `tests/hub/core/test_ui_registry.py`, `tests/hub/ui/test_window_chrome.py`,
  `tests/hub/ui/test_footer.py`

## WHAT

### `hub/ui/base.py`

```python
class HubEngineLike(ToggleTarget, Protocol):
    def refresh(self, source: str | None = None, full: bool = False) -> Future[RefreshOutcome]:
        """Poll one source (or every enabled one) now, bypassing the policy."""
```

### `hub/ui/footer.py`

```python
class FooterBar:
    busy: QLabel   # hidden; left zone, right after the message slot
    def set_busy(self, text: str) -> None:
        """Show ``text`` in the neutral busy slot; an empty text hides it."""
```
`update_items` starts left-zone positions at 2 (message slot, busy slot).

### `hub/ui/window_chrome.py`

```python
REFRESH_GLYPH = "⟳"
REFRESH_TOOLTIP = "Refresh all (F5)"
BUSY_TEXT = "refreshing…"

class WindowChrome(WindowActions):
    refresh_action: QAction        # text "Refresh", iconText "⟳", toolTip REFRESH_TOOLTIP, shortcut F5
    full_refresh_action: QAction   # text "Full refresh", shortcut Shift+F5
    def _build_refresh_actions(self) -> None: ...
    def _on_refresh(self, _checked: bool = False) -> None: ...       # Shift held → full
    def _on_full_refresh(self, _checked: bool = False) -> None: ...
    def _run_refresh(self, full: bool) -> None: ...
    def _refresh_done(self) -> None: ...
```

### `hub/ui/main_window.py`

In `__init__`: call `self._build_refresh_actions()` before `self._build_toolbar()`.

### `tests/hub/conftest.py` — `FakeEngine` (keep it small; file cap 750 lines)

```python
self.refreshes: list[tuple[str | None, bool]] = []
self.refresh_future: Future[RefreshOutcome] = resolved(RefreshOutcome.DONE)

def refresh(self, source: str | None = None, full: bool = False) -> Future[RefreshOutcome]:
    """Record the call; return ``refresh_future``."""
```

## HOW

- `_build_refresh_actions` creates both `QAction`s (parent `self`); `setIconText("⟳")` makes the
  toolbar's tool button show the glyph while the View menu shows `Refresh`. The glyph is text, so
  it follows the palette's text colour; no icon asset, no `SP_BrowserReload`.
  `refresh_action.setToolTip(REFRESH_TOOLTIP)` here, so the tooltip reads `Refresh all (F5)`
  before the first `_refresh_done` (Qt's default tooltip would be the action text).
- `_build_toolbar` ends with: a `QWidget` spacer with
  `QSizePolicy(Expanding, Preferred)` via `addWidget`, then `toolbar.addAction(refresh_action)`.
- `_build_menus` first adds `refresh_action`, `full_refresh_action` and a separator to
  `self.menu("View")`, then the registry entries → View is the first menu.
- Shift detection: `QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier`
  (call through `QApplication` so tests can monkeypatch it).
- Done callback: `future.add_done_callback(lambda _f: self._bridge.invoke.emit(self._refresh_done))`
  — it may run on `hub-publish` or synchronously on the UI thread; the queued `invoke` handles
  both.
- Disabling both actions is the only guard: disabled actions ignore F5, Shift+F5, clicks and
  menu entries. The combined future covers directly started sources only (followers may still
  run) — accepted by the issue.
- Outcome is not displayed: `PAUSED` / `ERROR` already show in existing footer items.
- Remove `REFRESH` / `FULL_REFRESH` from `ACTIONS` and the two `MenuEntry("View", "refresh"…)`,
  `("View", "full_refresh"…)`; delete `actions/refresh.py` and its test file. `MenuEntry.shortcut`
  stays (used by Add favourite…).

## ALGORITHM

```
_on_refresh: shift = QApplication.keyboardModifiers() & ShiftModifier; _run_refresh(bool(shift))
_run_refresh(full): refresh_action/full_refresh_action.setEnabled(False); footer.set_busy(BUSY_TEXT)
    future = engine.refresh(None, full)
    future.add_done_callback(lambda _f: bridge.invoke.emit(self._refresh_done))
_refresh_done: enable both actions; footer.set_busy("")
    refresh_action.setToolTip(f"{REFRESH_TOOLTIP} · last refresh {datetime.now():%H:%M:%S}")
```

## DATA

- Tooltip before the first manual refresh: `Refresh all (F5)`; after:
  `Refresh all (F5) · last refresh HH:MM:SS` (local time of completion).
- `FakeEngine.refreshes` entries: `(None, False)` for refresh, `(None, True)` for full.

## Tests (write first)

`tests/hub/core/test_engine_sources.py` (unit, refresh routing):
- `test_refresh_all_full_reaches_every_enabled_source`: two `FakeSource`s (distinct names);
  `engine.refresh(None, full=True).result(5)` is `DONE` and both sources' last context has
  `full is True`.

`tests/hub/core/test_ui_registry.py`:
- `test_menu_entries_registered`: the two refresh entries are gone.

`tests/hub/ui/test_footer.py`:
- `set_busy("refreshing…")` shows the busy label with that text in the left zone after the
  message slot; `set_busy("")` hides it; items still render after it. Check visibility with
  `footer.busy.isVisibleTo(footer)`, as the existing footer tests do (the footer is never shown).

`tests/hub/ui/test_window_chrome.py` (`hub_ui_integration`):
- View is the first menu-bar menu; Help still the last.
- `refresh_action.shortcut() == QKeySequence("F5")`,
  `full_refresh_action.shortcut() == QKeySequence("Shift+F5")`; both are in the View menu
  (texts `Refresh`, `Full refresh`) — update `test_add_favourite_menu_entry_has_its_shortcut`
  accordingly.
- Placement: `toolbar.actions()[-1] is refresh_action`; the widget of `actions()[-2]` has
  horizontal policy `QSizePolicy.Policy.Expanding`; `toolbar.widgetForAction(refresh_action)
  .text() == "⟳"`; initial tooltip `Refresh all (F5)`.
- Routing: `refresh_action.trigger()` → `engine.refreshes == [(None, False)]`;
  `full_refresh_action.trigger()` → `(None, True)`; with
  `QApplication.keyboardModifiers` monkeypatched to return `ShiftModifier`,
  `refresh_action.trigger()` → `(None, True)`. Between successive triggers call
  `qtbot.waitUntil(refresh_action.isEnabled)` (or use a fresh window per case): each trigger
  disables both actions until the queued `_refresh_done` runs, and in Qt 6 `trigger()` on a
  disabled action does nothing.
- Busy: set `engine.refresh_future = Future()`; trigger; both actions disabled and
  `footer.busy.isVisibleTo(footer)` with text `refreshing…`; `set_result(RefreshOutcome.DONE)`;
  `qtbot.waitUntil` both enabled, `not footer.busy.isVisibleTo(footer)`, tooltip starts with
  `Refresh all (F5) · last refresh `. (`make_hub_window` never shows the window, so
  `isVisible()` is always `False`.)
- Rate-limit pause: set `engine.refresh_future = resolved(RefreshOutcome.PAUSED)`; trigger
  `refresh_action`; `qtbot.waitUntil` both actions enabled again and
  `not footer.busy.isVisibleTo(footer)`.

Delete `tests/hub/core/actions/test_refresh.py`.

## Docs

`docs/hub/architecture.md`, row "Toolbar toggles, menu entries": refresh is UI-owned — the window's
Refresh (F5) and Full refresh (Shift+F5) `QAction`s, shared by the View menu and the toolbar ⟳
button, call `engine.refresh(None, full)`; no registry action.

## Checks

- `mcp__mcp-tools-py__run_format_code`
- `mcp__mcp-tools-py__run_mypy_check`, `mcp__mcp-tools-py__run_ruff_check`,
  `mcp__mcp-tools-py__run_lint_imports_check`
- Unit: `tests/hub/core/test_engine_sources.py`, `tests/hub/core/test_ui_registry.py`,
  `tests/hub/ui/test_engine_protocol.py`, `tests/hub/core/actions/test_kept_merged.py` with the
  unit filter.
- Qt: `tests/hub/ui/test_window_chrome.py`, `tests/hub/ui/test_footer.py`,
  `tests/hub/ui/test_main_window.py` with `markers=["hub_ui_integration"]`.
- Full unit suite once at the end (unit filter, no paths).
- `mcp__mcp-workspace__check_file_size` (default limit): `tests/hub/conftest.py` must stay ≤ 750.

## Commit

`feat(hub): refresh button with F5 / Shift+F5 shared with the View menu`
