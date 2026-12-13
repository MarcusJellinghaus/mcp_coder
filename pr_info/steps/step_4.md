# Step 4 — Toolbar: separator rule and 1.5× refresh button

## LLM prompt

Read `pr_info/steps/summary.md` (design change 4), then implement this step (`pr_info/steps/step_4.md`) only. Write the tests first, then the implementation. One commit.

## WHERE

- `src/mcp_coder/hub/ui/chrome.py` — constants, two stylesheet rules in `apply_chrome`, docstring.
- `src/mcp_coder/hub/ui/window_chrome.py` — `_build_toolbar` names the refresh button.
- `tests/hub/ui/test_chrome.py`

## WHAT

```python
REFRESH_BUTTON_NAME = "refresh_button"
"""Object name of the toolbar's refresh button; the stylesheet sizes it."""

REFRESH_FONT_SCALE = 1.5
"""Refresh button font size relative to the application font."""

SEPARATOR_MARGIN = 10
"""Horizontal space on each side of a toolbar separator, in pixels."""
```

`apply_chrome(window, toolbar)` keeps its signature.

## HOW

- `window_chrome._build_toolbar`, after `toolbar.addAction(self.refresh_action)`:
  `toolbar.widgetForAction(self.refresh_action).setObjectName(REFRESH_BUTTON_NAME)` (import from `.chrome`). `_build_toolbar` runs before `apply_chrome` in `HubMainWindow.__init__`.
- `apply_chrome` appends to the toolbar stylesheet:
  - `QToolBar::separator { width: 1px; background: <line>; margin: 0 10px; }` — `line` from `chrome_colours`; styles every toolbar separator, including the one `_build_prs_combo` adds.
  - `QToolButton#refresh_button { font-size: <size>pt; }` with `size = QApplication.font().pointSizeF() * REFRESH_FONT_SCALE`.
- The size reads the application font, never the zoom; `apply_chrome` is re-run only by `_apply_palette`, which recomputes the same size.
- Docstrings: `apply_chrome` mentions the separators and the refresh button.

## ALGORITHM

```
size = QApplication.font().pointSizeF() * REFRESH_FONT_SCALE
stylesheet += f"QToolBar::separator {{ width: 1px; background: {line.name()}; margin: 0 {SEPARATOR_MARGIN}px; }}"
stylesheet += f"QToolButton#{REFRESH_BUTTON_NAME} {{ font-size: {size:g}pt; }}"
toolbar.setStyleSheet(stylesheet)
```

## DATA

- Refresh button font point size == 1.5 × application font point size (13.5 pt for a 9 pt app font).

## Tests (write first)

In `test_chrome.py` (existing `hub_window` fixture):

- `test_toolbar_separator_rule_uses_the_line_colour`: after `apply_chrome`, the toolbar stylesheet contains `QToolBar::separator` with `width: 1px`, the `line` colour from `chrome_colours` and `margin: 0 10px`.
- `test_refresh_button_is_one_and_a_half_times_the_app_font`: `button = hub_window.toolbar.widgetForAction(hub_window.refresh_action)`; `button.objectName() == REFRESH_BUTTON_NAME`; after polishing (`button.ensurePolished()`), `button.font().pointSizeF() == pytest.approx(QApplication.font().pointSizeF() * 1.5)`; the same after calling `apply_chrome` a second time and after `hub_window.set_zoom(2.0)`.
