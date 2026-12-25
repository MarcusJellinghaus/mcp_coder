# Step 3 — Readable toolbar button text (light and dark palettes)

Issue #1937, section 2 (macOS buttons). See `pr_info/steps/summary.md`.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file, `pr_info/steps/step_3.md`. Implement step 3
> only: set the text colour of enabled toolbar buttons explicitly (black or white from
> the background's lightness), pressed and unpressed, in `hub/ui/chrome.py`. The disabled
> look and the green switch buttons stay as they are. Write the tests first, then the
> implementation. Finish with one commit containing tests and implementation, with all
> checks passing.

## WHERE

- `src/mcp_coder/hub/ui/chrome.py` — `toggle_colours`, `apply_chrome`, new `readable_text`
- Tests: `tests/hub/ui/test_chrome.py`

## WHAT

```python
def readable_text(background: QColor) -> QColor:
    """Return black on a light background (lightness >= 128), else white."""

def toggle_colours(palette: QPalette) -> tuple[QColor, QColor, QColor, QColor]:
    """(checked fill = Mid, checked text = readable_text(Mid), switch fill, switch text)."""
```

Add `readable_text` to `__all__`.

## HOW

Toolbar stylesheet in `apply_chrome`, in this order (later rules of equal specificity win;
the switch rule must stay last):

```
QToolBar QPushButton:enabled { color: <readable_text(Button)>; }
QToolBar QPushButton:checked { background-color: <Mid>; }
QToolBar QPushButton:checked:enabled { color: <readable_text(Mid)>; }
QToolBar QPushButton[kind="switch"]:checked { background-color: ...; color: ...; }   # unchanged
```

- `:enabled` keeps the style's disabled text colour for disabled buttons (probed with Fusion).
- `Button` = `palette.color(QPalette.ColorRole.Button)`.
- Stylesheets stay on the menu bar and the toolbar only.
- Docstrings: say why the colour is explicit (on macOS dark mode the palette's
  `ButtonText` gave black text on a dark button).

## ALGORITHM

```
readable_text(bg): return QColor("#000000") if bg.lightness() >= 128 else QColor("#ffffff")
apply_chrome: button_text = readable_text(palette Button); fill, text, sw, swt = toggle_colours(palette)
              write the four rules above, then the separator and refresh rules as today
```

## DATA

No new data; `toggle_colours` keeps its 4-tuple shape, only its second item changes.

## TESTS

- `test_chrome.py` (marker `hub_ui_integration`):
  - update `test_toggle_colours_follow_the_palette`: checked text is `readable_text(Mid)`
    instead of `ButtonText`
  - `test_readable_text`: light (`#f0f0f0`) → black, dark (`#2d2d2d`) → white
  - light and dark palettes, with `ButtonText` deliberately set to the wrong colour
    (black on dark, white on light): the toolbar stylesheet carries
    `QPushButton:enabled { color: <readable_text(Button)> }` and
    `QPushButton:checked:enabled { color: <readable_text(Mid)> }`, and the chosen colour's
    lightness differs from its background's by at least 100 (readable contrast)
  - the switch rule comes after the `:checked:enabled` rule in the stylesheet
  - existing `test_toolbar_stylesheet_carries_the_checked_rules` keeps passing
- Slow / integration tests: `hub_ui_integration` — `tests/hub/ui/test_chrome.py`.
