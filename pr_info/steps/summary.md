# Summary — #1732 feat(hub): dark mode (View → Theme) and visible column separators in the header

Part of epic #1719. Blocks #1729. Builds on #1721 (must be merged into this branch first — see Step 1 precondition).

## Goal

1. **Theme**: setting `ui.theme` = `"system"` (default) / `"light"` / `"dark"` in `hub.json`; menu **View → Theme → System / Light / Dark** (radio items) applies at once. Fusion style always; colour scheme via `QGuiApplication.styleHints().setColorScheme(...)` (Qt ≥ 6.8). "System" follows Windows live.
2. **Readable colours in dark**: every fixed colour that does not come from the palette gets a dark variant or becomes palette-derived; everything re-applies live on a palette change.
3. **Header column separators**: a thin 1-px line in palette `Mid` at every header section's right edge, except after the last visible section; `FilterHeaderStyle` gets an explicit `Fusion` base style.

## Architectural / design changes

| Area | Change |
|---|---|
| New UI module `hub/ui/theme.py` | The one home of theme logic: `THEME_KEY`, `THEMES` (name → `Qt.ColorScheme`), `resolve_theme`, the **`apply_theme(app, theme)` seam** (`setStyle("Fusion")` + `styleHints().setColorScheme`), `build_theme_menu`, `is_dark(palette)`, `DARK_BACKGROUNDS` and `background(colour, dark)`. Imports nothing from other `hub/ui` modules (no import cycles: `tree_model`, `footer`, `chrome`, `log_view`, `main_window`, `app` import it). |
| Settings | `DEFAULTS["ui"] = {"theme": "system"}`. Validation is `resolve_theme` (invalid → `"system"`). No new `hub/core` module. |
| Startup | `run_hub` applies the saved theme after `build_engine`, before `HubMainWindow`; an invalid saved value logs one warning after `engine.start()` (like `_apply_saved_log_level`). |
| Light / dark decision | `is_dark(palette)` = `Window.lightness() < 128`. Same rule #1729 will use. |
| Backgrounds (attention tints, Jenkins cells) | One explicit lookup table `DARK_BACKGROUNDS` (light hex → dark hex) applied by `background(colour, dark)` in the UI. `hub/core` stays Qt- and theme-free; `ATTENTION_COLOURS` and the core `*_BG` constants stay the light colours (tray keeps them). A test pins that every light colour has a dark entry. |
| Text colours | Footer message and log warning / error lines: light constant + dark constant, picked with `is_dark`. Filter glyph of a filtered column: palette `Link` (replaces `ACTIVE_COLOUR`). `GREY` unchanged (≈4:1 contrast on both white and Fusion dark base — analytical, confirmed by screenshot). Status chips unchanged (darkest shipped label colour `#b60205` stays visible on dark — screenshot check). |
| Palette-derived chrome | `header_band`: `Base.darker(105)` light, `Base.lighter(135)` dark. Chrome tint: `Window.darker(106)` light, `Window.lighter(160)` dark (`#1e1e1e` → `#303030`, a visible step; `darker` on near-black changes lightness by ~7 only). |
| Header | `FilterHeaderStyle.__init__` → `super().__init__("Fusion")`. `drawControl(CE_HeaderSection)`: base draws, then a 1-px `Mid` line at `rect.right()`, inset 4 px top/bottom; skipped when `option.position` is `End` / `OnlyOneSection`. |
| Live re-apply | `HubMainWindow.changeEvent(PaletteChange)` defers (`QTimer.singleShot(0, …)`, so child widgets have their new palette) `_apply_palette`: re-run `apply_chrome`, `model.reset_palette_cache()` + tree viewport update, header viewport update, re-render the footer from `model.snapshot.footer`. The log list needs nothing: its model reads the palette in `data()` and the view repaints itself. |
| Dependencies | `PySide6>=6.8` (`hub`), `PySide6-Essentials>=6.8` (`hub-test`) — applied to `pyproject.toml` during planning. |

### Decisions taken in planning (deviate from the issue's wording, not its requirements)

- Jenkins backgrounds use the same explicit dark table as the attention tints instead of blending with `Base` (blending near-white pastels gives near-grey; RED vs DARK_RED would hardly differ).
- Filter glyph uses palette `Link` in both themes (light changes from `#0b5ed7` to the palette's link colour — same as link cells).
- `GREY` and chip borders are not changed; readability is confirmed by the screenshot pair.

## Files

### Created
- `src/mcp_coder/hub/ui/theme.py`
- `tests/hub/ui/test_theme.py`

### Modified
- `pyproject.toml` — PySide6 minimum 6.8, comment (already applied during planning)
- `src/mcp_coder/hub/core/settings.py` — `DEFAULTS["ui"]`
- `src/mcp_coder/hub/ui/app.py` — apply theme at start, invalid-value warning
- `src/mcp_coder/hub/ui/main_window.py` — Theme submenu in `_build_view_entries`, `changeEvent`, `_apply_palette`
- `src/mcp_coder/hub/ui/filter_header.py` — Fusion base, separators, glyph colour from `Link`
- `src/mcp_coder/hub/ui/tree_model.py` — dark backgrounds, dark header band, `reset_palette_cache`
- `src/mcp_coder/hub/ui/footer.py` — dark attention backgrounds, dark message style
- `src/mcp_coder/hub/ui/chrome.py` — dark tint factor
- `src/mcp_coder/hub/ui/log_view.py` — dark warning / error colours
- `docs/hub/data-model.md`, `docs/hub/data-inventory/hub-memory-and-settings.md` — `ui.theme` key
- `docs/hub/architecture.md` — extra `hub = ["PySide6>=6.8"]` (line ~193)
- Tests: `tests/hub/core/test_settings.py`, `tests/hub/ui/test_app.py`, `tests/hub/ui/test_filter_header.py`, `tests/hub/ui/test_tree_model_roles.py`, `tests/hub/ui/test_footer.py`, `tests/hub/ui/test_chrome.py`, `tests/hub/ui/test_log_view.py`, `tests/hub/ui/test_main_window.py`

## Steps

1. Theme setting, `theme.py` seam, apply at start (+ docs)
2. View → Theme menu
3. Header: Fusion base style and column separators
4. Dark backgrounds and palette-derived chrome (`is_dark`, `DARK_BACKGROUNDS`)
5. Dark text colours: footer message, log lines, filter glyph
6. Live re-apply on palette change

## Testing conventions

- Qt tests carry `pytestmark = pytest.mark.hub_ui_integration` and `pytest.importorskip("pytestqt")` / `("PySide6.QtWidgets")`, like the existing `tests/hub/ui/*` files. They need only local Qt (offscreen) → run the changed Qt test files with `markers=["hub_ui_integration"]`.
- The shared `QApplication` (`tests/hub/ui/conftest.py`): a test that changes the app style, colour scheme or palette restores it. Under `offscreen`, `setColorScheme` has no effect → test the `apply_theme` seam with a fake app / spy, and colours with constructed `QPalette`s.
- Qt-free tests (settings default) run in the unit suite.

## Manual check (PR description)

Screenshot pair light / dark: attention row tints, Jenkins cells, status chips, grey text, links, filter glyph, header separators, log dock, a dialog, a tooltip; "System" following a live Windows switch.
