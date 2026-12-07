# Step 9 — Tray extension: icon, count, menu, close-to-tray

## LLM prompt
Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_9.md`).
Implement step 9 only: write the tests first, then the code, then run the checks
listed in the summary (incl. the `hub_ui_integration` tests,
`run_lint_imports_check`, `run_vulture_check`) until all pass. This step is
exactly one commit. Notifications come in step 10.

## WHERE
- New `src/mcp_coder/hub/ui/tray.py`
- `src/mcp_coder/hub/ui/extensions/__init__.py` (register `"tray"`)
- `src/mcp_coder/hub/core/settings.py` (`DEFAULTS`)
- `tests/hub/ui/conftest.py` (autouse no-tray fixture, opt-in `fake_tray`)
- Tests: new `tests/hub/ui/test_tray.py`

## WHAT
`settings.DEFAULTS` gains `"tray": {"close_to_tray": True}`.

`tray.py`:
```python
logger = logging.getLogger(__name__)
TRAY_CLASS: Any = QSystemTrayIcon
"""Tray icon class; tests replace it with a fake."""
TOOLTIP_MAX = 127   # Windows truncates longer tooltips

def tray_available() -> bool:
    """Return whether a system tray exists (module function: tests patch it)."""
def paint_icon(level: Attention, count: int) -> QIcon: ...
def tooltip_text(count: int) -> str: ...

class HubTray(QObject):
    """Tray icon, menu and close-to-tray of one hub window; child of the window."""
    def __init__(self, window: HubMainWindow, app: QApplication,
                 engine: HubEngineLike) -> None: ...
    icon: Any | None                      # TRAY_CLASS instance; None without a tray
    close_to_tray_action: QAction | None
    quit_action: QAction | None
    def on_snapshot(self, snapshot: HubSnapshot) -> None: ...   # icon + tooltip
    def _keep_open(self) -> bool: ...                           # close hook
    def _set_close_to_tray(self, checked: bool) -> None: ...
    def _on_activated(self, reason: object) -> None: ...

def install(window, bridge, app, engine) -> None:
    """Create the ``HubTray`` and connect it to ``bridge.snapshot_ready``."""
```
`extensions/__init__.py`: `from .. import favourites, tray`;
`UI_EXTENSIONS = [UiExtension("favourites", favourites.install), UiExtension("tray", tray.install)]`.
`tray.py` must not import `extensions`; window / bridge types under `TYPE_CHECKING`.

## HOW
- `HubTray(window)` is parented to the window (kept alive, found by
  `window.findChild(HubTray)`).
- `bridge.snapshot_ready.connect(hub_tray.on_snapshot)` always (step 10 adds the
  notification logic there, also without a tray).
- Without a tray (`tray_available()` False): no icon, no menu, no close hook,
  `quitOnLastWindowClosed` untouched.
- With a tray:
  - `icon = TRAY_CLASS(window)`; `setIcon(paint_icon(NONE, 0))`,
    `setToolTip(tooltip_text(0))`, context menu, `show()`.
  - Menu (`QMenu(window)`): "Show" → `window.show_and_raise`; "Close to tray"
    checkable, checked = `engine.settings.get("tray.close_to_tray")`, `toggled` →
    `_set_close_to_tray`; separator; "Quit" → `app.quit`.
  - `icon.activated` → `_on_activated`: `Trigger` / `DoubleClick` →
    `window.show_and_raise()`.
  - `window.close_hooks.append(self._keep_open)`;
    `app.setQuitOnLastWindowClosed(not close_to_tray)`.
  - `app.aboutToQuit.connect(icon.hide)` (no ghost icon on Windows).
- No "quitting" flag: `app.quit()` closes visible windows first; the hook hides
  the window, so no visible window is left and the quit goes through (probed).

## ALGORITHM
```
on_snapshot(s): if icon: icon.setIcon(paint_icon(worst_level(s), attention_count(s)))
                         icon.setToolTip(tooltip_text(attention_count(s)))
_keep_open(): return close_to_tray_action.isChecked()
_set_close_to_tray(on): settings.update("tray", lambda old: {**dict(old or {}), "close_to_tray": on}, notify=False)
                        app.setQuitOnLastWindowClosed(not on)
paint_icon(level, n): 32x32 transparent QPixmap; QPainter ellipse filled
    ATTENTION_COLOURS.get(level, GREY); n > 0 → centred text ("99+" above 99)
```

## DATA
- `tooltip_text(0) == "mcp-coder hub: no issue needs attention"`,
  `tooltip_text(1) == "mcp-coder hub: 1 issue needs attention"`,
  `tooltip_text(3) == "mcp-coder hub: 3 issues need attention"`; ≤ 127 chars.
- `hub.json`: `{"tray": {"close_to_tray": false}}` after unchecking.

## Tests (write first)
`tests/hub/ui/conftest.py` (keep PySide6 imports inside fixture bodies):
- autouse `_no_system_tray(monkeypatch)`: import `mcp_coder.hub.ui.tray` inside
  a `try/except ImportError: return`; patch `tray_available` → `False`.
- `fake_tray(qapp, monkeypatch)`: defines `FakeTray(QObject)` with
  `activated = Signal(object)`, `messageClicked = Signal()`, a class-level
  `instances` list and recording `setIcon`, `setToolTip`, `setContextMenu`,
  `show`, `hide`, `showMessage(title, text, *args)` (appends to `messages`);
  patches `tray.TRAY_CLASS` and `tray.tray_available` → `True`; saves and restores
  `qapp.quitOnLastWindowClosed()`; returns `FakeTray`.
  Tests request `fake_tray` before `make_hub_window`.

`tests/hub/ui/test_tray.py` (`hub_ui_integration`):
- no tray: window builds, `findChild(HubTray).icon is None`, no close hook,
  closing the window closes it.
- fake tray: one instance, shown, tooltip `tooltip_text(0)`.
- count follows snapshots: emit snapshots with 0, 2 (red + dark red), 1 non-context
  red + 1 context red → tooltip count 0, 2, 1 (`qtbot.waitUntil`).
- `paint_icon` returns a non-null icon for each level and for counts 0, 5, 150.
- tray click (`activated.emit(QSystemTrayIcon.ActivationReason.Trigger)`) on a
  hidden window → window visible.
- close-to-tray default on: `window.close()` on a shown window → window hidden,
  not destroyed; `qapp.quitOnLastWindowClosed()` is False.
- uncheck "Close to tray" → `hub.json` has `tray.close_to_tray == False`,
  `quitOnLastWindowClosed()` True, `window.close()` closes it.
- a new window over the same settings file starts with the action unchecked.
- `Settings({}).get("tray.close_to_tray") is True`.
