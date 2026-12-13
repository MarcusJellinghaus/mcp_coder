# Step 3 — File menu: Exit (`Ctrl+Q`) and the tray's Close to tray

## LLM prompt

Read `pr_info/steps/summary.md` (design change 3), then implement this step (`pr_info/steps/step_3.md`) only. Write the tests first, then the implementation. One commit.

## WHERE

- `src/mcp_coder/hub/ui/window_chrome.py` — new `_build_file_menu`; `_build_menus` docstring; module / class docstring mention File.
- `src/mcp_coder/hub/ui/main_window.py` — call `self._build_file_menu()` right before `self._build_menus()`.
- `src/mcp_coder/hub/ui/tray.py` — `HubTray._build` appends `close_action` to the File menu.
- `tests/hub/ui/test_window_chrome.py`, `tests/hub/ui/test_tray.py`, `tests/hub/ui/test_app.py`
- `docs/hub/data-inventory/hub-memory-and-settings.md` — `tray.close_to_tray` row: set from the tray menu and File → Close to tray.

## WHAT

```python
EXIT_SHORTCUT = "Ctrl+Q"

def _build_file_menu(self) -> None:
    """Add File → Exit (Ctrl+Q); created first, so File is the first menu.

    Exit quits through ``QApplication.quit``, the path of tray Quit, so the
    state is saved via ``aboutToQuit`` also with close-to-tray on.
    """
```

## HOW

- `menu()` appends menus in creation order; `_build_file_menu` runs before `_build_menus`, so File precedes View.
- `_build_menus` docstring: "The refresh actions come first, so View follows File."
- `tray.HubTray._build`, after creating `close_action`: `window.menu("File").addAction(close_action)`. Same `QAction` in both menus → checked state is shared. `_build` already returns early without a system tray, so no tray → no File → Close to tray.
- Exit is connected with `act.triggered.connect(QApplication.quit)` (static slot; ignores `checked`).

## ALGORITHM

```
file_menu = self.menu("File")
exit_act = file_menu.addAction("Exit")
exit_act.setShortcut(QKeySequence(EXIT_SHORTCUT))
exit_act.triggered.connect(QApplication.quit)
```

## DATA

- Menu bar order: File, View, …, Help. File: Exit, then (with a tray) Close to tray.

## Tests (write first)

- `test_window_chrome.py`: rename / rewrite `test_view_is_the_first_menu_and_starts_with_the_refresh_actions` → File is `menuBar().actions()[0]`, View is `[1]` and still starts with Refresh / Full refresh; File contains `Exit` with shortcut `Ctrl+Q`.
- `test_tray.py` (with `fake_tray`): `hub_tray.close_to_tray_action in window.menu("File").actions()`; toggling it from File updates the tray menu entry (same object) and the saved setting.
- `test_tray.py` (tray unavailable): File has no "Close to tray" entry.
- `test_app.py`: `test_file_exit_with_window_visible_saves_state_and_stops_engine` (with `fake_tray`), mirroring `test_tray_quit_with_window_visible_saves_state_and_stops_engine`: via `_visible_with_close_to_tray`, trigger the File menu's `Exit` action of `_hub_windows()[0]`; assert `run_hub(...) == 0`, `state == [True, True]`, `window` / `table` saved, engine stopped.
