# Summary — #1729 feat(hub): toolbar toggles as raised push buttons; refresh button (F5)

Part of #1719. Builds on #1721 (`Show favourites` toggle) and #1732 (Fusion style, dark mode,
`apply_chrome` re-run on `PaletteChange`).

## Goal

1. Toolbar toggles become raised, checkable `QPushButton`s in two labelled groups:
   - `Show:` `Bot` `Human` `Unassigned` `Favourites` — filters; state shown by the pressed,
     `Highlight`-filled look.
   - `Automation:` `Launch interactive: ON|OFF` `Launch bot: ON|OFF` — switches; state in the
     text, checked ones filled green (light / dark variant).
   - `--no-launch`: automation buttons unpressed, disabled, text `… : OFF (--no-launch)`;
     `hub.json` is not written.
2. A ⟳ refresh button at the right end of the toolbar. F5 = refresh all, Shift+F5 (or Shift+click)
   = full refresh. View → Refresh / Full refresh share the same two `QAction`s. Both call
   `engine.refresh(None, full)`; the actions stay disabled and the footer shows `refreshing…`
   until the combined future completes. Tooltip: `Refresh all (F5) · last refresh HH:MM:SS`.

## Architectural / design changes

- **`ToolbarToggle` (Qt-free, `hub/core/ui_registry.py`)** gains `kind: "filter" | "switch"`
  (default `"filter"`) and `group: str | None` (default `None`). A pure `toggle_text(toggle,
  checked, no_launch)` builds the button text. `hub.core` stays Qt-free; the UI passes
  `options.no_launch and locked_by_no_launch(key)` as `no_launch`.
- **Toolbar rendering (`hub/ui/window_chrome.py`)**: one `QPushButton` per toggle via
  `addWidget` (`NoFocus`, dynamic property `kind` set before polish). A separator plus a
  `QLabel("<group>:")` starts each group (label only when the group has a name).
  `toggle_actions` keeps its name, type `dict[str, QPushButton]`.
- **Checked look (`hub/ui/chrome.py`)**: `apply_chrome` remains the only owner of
  `toolbar.setStyleSheet`; it appends `QPushButton:checked` (palette `Highlight` /
  `HighlightedText`) and `QPushButton[kind="switch"]:checked` (green) rules. A pure
  `toggle_colours(palette)` next to `chrome_colours` picks the colours. Theme switches re-apply
  through #1732's existing `changeEvent → _apply_palette → apply_chrome` path.
- **Refresh routing moves from the action registry to the UI**: the global actions `refresh` /
  `full_refresh` (`hub/core/actions/refresh.py`) and their two `MenuEntry`s are removed. The
  window owns `refresh_action` (F5) and `full_refresh_action` (Shift+F5), shared by the View menu
  and the toolbar; they call `engine.refresh(None, full)`, which already exists on `HubEngine`.
  `HubEngineLike` and the test `FakeEngine` gain `refresh`.
  Reason: an action's future resolves before its requested refreshes start, so only
  `engine.refresh` lets the button stay disabled until done; one shared action avoids Qt's
  ambiguous-shortcut problem.
- **Menu order**: the two refresh actions are added to View first in `_build_menus`, so View stays
  the first menu after the View registry entries no longer start at order 10.
- **Footer (`hub/ui/footer.py`)**: a neutral busy label (`FooterBar.set_busy(text)`) after the
  red message slot in the left zone.
- No new modules, no new engine code. Refresh logic is two small methods on `WindowChrome`;
  disabling both actions while running is the only re-entrancy guard needed.

## Files

Modified:
- `src/mcp_coder/hub/core/ui_registry.py` — `ToolbarToggle.kind` / `group`, labels, `toggle_text`,
  refresh `MenuEntry`s removed
- `src/mcp_coder/hub/core/actions/__init__.py` — `REFRESH`, `FULL_REFRESH` removed from `ACTIONS`
- `src/mcp_coder/hub/ui/base.py` — `HubEngineLike.refresh`
- `src/mcp_coder/hub/ui/window_chrome.py` — push buttons, groups, refresh actions / button
- `src/mcp_coder/hub/ui/main_window.py` — `toggle_actions` type, build order
- `src/mcp_coder/hub/ui/chrome.py` — `toggle_colours`, checked rules in `apply_chrome`
- `src/mcp_coder/hub/ui/footer.py` — `busy` label, `set_busy`
- `docs/hub/architecture.md` — toolbar / menu registry row
- `tests/hub/conftest.py` — `FakeEngine.refresh`
- `tests/hub/core/test_ui_registry.py`, `tests/hub/core/test_engine_sources.py`
- `tests/hub/ui/test_window_chrome.py`, `tests/hub/ui/test_launch_bot_ui.py`,
  `tests/hub/ui/test_chrome.py`, `tests/hub/ui/test_main_window.py`, `tests/hub/ui/test_footer.py`

Deleted:
- `src/mcp_coder/hub/core/actions/refresh.py`
- `tests/hub/core/actions/test_refresh.py`

Created: none (besides `pr_info/steps/*`).

## Steps

1. `step_1.md` — toggles as raised push buttons (registry fields, `toggle_text`, rendering,
   checked colours).
2. `step_2.md` — refresh actions, ⟳ button, F5 / Shift+F5, footer busy slot, removal of the
   refresh actions.

## Test commands

Unit filter (Qt-free tests):

```python
mcp__mcp-tools-py__run_pytest_check(markers=["not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not mlflow_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration and not integration"], extra_args=[<relative test paths>])
```

Qt tests (local only, needed here):

```python
mcp__mcp-tools-py__run_pytest_check(markers=["hub_ui_integration"], extra_args=[<relative test paths>])
```
