# Step 11 — Window chrome

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_11.md`) only. Write the tests first, then the code. Run every check in the summary's "Checks" section, including the `hub_ui_integration` run, and fix failures. One commit.

## WHERE
- New `src/mcp_coder/hub/ui/chrome.py`
- `src/mcp_coder/hub/ui/main_window.py` (call after the toolbar and menus are built)
- Tests: new `tests/hub/ui/test_chrome.py`

## WHAT
```python
def chrome_colours(palette: QPalette) -> tuple[QColor, QColor]   # (tint, line)
def apply_chrome(window: QMainWindow, toolbar: QToolBar) -> None
```

## HOW
- Tint = `palette.color(QPalette.ColorRole.Window).darker(106)`; line = `palette.color(QPalette.ColorRole.Mid)`. Works in dark mode (darker of dark).
- Widget-level stylesheets only — never on the window or application, so the header's `FilterHeaderStyle` (`QProxyStyle`) is not affected:
  - `menuBar().setStyleSheet("QMenuBar { background-color: <tint>; }")`
  - `toolbar.setStyleSheet("QToolBar { background-color: <tint>; border: none; border-bottom: 1px solid <line>; }")`
- Toolbar toggles unchanged.
- Manual check on real Windows (summary): if the Vista style ignores the tint, keep only the `border-bottom` line.

## ALGORITHM
```
tint, line = chrome_colours(window.palette())
window.menuBar().setStyleSheet(...tint...)
toolbar.setStyleSheet(...tint..., ...line...)
```

## DATA
Colours as `#rrggbb` (`QColor.name()`).

## Tests
- Light and dark palettes: tint is darker than the window colour; stylesheets contain the tint and the line colour.
- The window and the tree header carry no stylesheet (`styleSheet() == ""`).

## Commit
`feat(hub): tinted menu bar and toolbar with separator line`
