# Step 4 — Dark backgrounds and palette-derived chrome

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md` exactly. Write the tests first, then the code. Run mypy, ruff and `tests/hub/ui/test_theme.py`, `test_tree_model_roles.py`, `test_footer.py`, `test_chrome.py`, `test_pr_column.py`, `test_main_window.py`, `test_jenkins_column.py` with `markers=["hub_ui_integration"]`. Format, then make exactly one commit.

## WHERE

- `src/mcp_coder/hub/ui/theme.py`
- `src/mcp_coder/hub/ui/tree_model.py`
- `src/mcp_coder/hub/ui/footer.py`
- `src/mcp_coder/hub/ui/chrome.py`
- Tests: `tests/hub/ui/test_theme.py`, `test_tree_model_roles.py`, `test_footer.py`, `test_chrome.py`

## WHAT

`theme.py`:

```python
DARK_BACKGROUNDS: dict[str, str] = {
    "#fff4c2": "#4d4221",  # attention yellow
    "#f9c9c9": "#5c2b2b",  # attention red
    "#e39a9a": "#7a2626",  # attention dark red
    "#fff3cd": "#4d4220",  # Jenkins waiting
    "#cfe2ff": "#1f3a5f",  # Jenkins running
    "#d1e7dd": "#1e4630",  # Jenkins success
    "#f8d7da": "#5c2b2b",  # Jenkins failed
}
"""Dark replacement of each light background (``QColor.name()`` keys)."""

def is_dark(palette: QPalette) -> bool: ...
def background(colour: QColor, dark: bool) -> QColor: ...
```

`tree_model.py`:

```python
def header_band(palette: QPalette) -> QColor: ...   # dark variant
class HubTreeModel:
    def reset_palette_cache(self) -> None: ...      # new, public
    def _is_dark(self) -> bool: ...                 # new, cached
```

`footer.py`: `_style(item: FooterItem, dark: bool) -> str`.

`chrome.py`: `_DARK_TINT_FACTOR = 160` (a `QColor.lighter` factor); `chrome_colours` lightens the window in dark, darkens it in light. A multiplicative `darker` on a near-black window (`#1e1e1e` → `#171717`) changes lightness by ~7 only; `lighter(160)` gives `#303030` (~18 steps).

## HOW

- `theme.py` imports nothing from other `hub/ui` modules (keys are hex literals; a test ties them to `ATTENTION_COLOURS` and the core Jenkins constants). Cache the mapped `QColor`s (`functools.lru_cache` on a `_colour(hex)` helper).
- `tree_model` imports `background`, `is_dark` from `.theme`; `ATTENTION_COLOURS` and `GREY` stay as they are (the tray keeps the light colours).
- `HubTreeModel.__init__`: `self._dark: bool | None = None`. `apply_snapshot` resets `_dark` where it resets `_band`. `reset_palette_cache()` sets both to `None` (step 6 calls it).
- `FooterBar.update_items` computes `dark = is_dark(self.palette())` once and passes it to `_style`.

## ALGORITHM

```
is_dark(palette): return palette.color(Window).lightness() < 128
background(colour, dark):
    mapped = DARK_BACKGROUNDS.get(colour.name()) if dark else None
    return colour if mapped is None else _colour(mapped)
header_band(palette): base = palette.color(Base); return base.lighter(135) if is_dark(palette) else base.darker(105)
_row_data BackgroundRole:
    if values.colour: return background(_qcolor(values.colour), self._is_dark())
    tint = ATTENTION_COLOURS.get(row.attention)
    if tint is not None: return background(tint, self._is_dark())
    return self._header_band() if header else None
```

`_is_dark()`: `if self._dark is None: self._dark = is_dark(QGuiApplication.palette())`; return it.
`chrome_colours`: `window = palette.color(Window)`; `tint = window.lighter(_DARK_TINT_FACTOR) if is_dark(palette) else window.darker(_TINT_FACTOR)`. Update the `_TINT_FACTOR` docstring ("darker of dark keeps dark mode working" is no longer the rule).
`footer._style`: `""` for `Attention.NONE`, else `f"background-color: {background(ATTENTION_COLOURS[item.attention], dark).name()};"`.

## DATA

- `is_dark` → `bool`; `background` → `QColor` (the input colour when light or unmapped).
- `DARK_BACKGROUNDS`: `dict[str, str]`, lowercase `#rrggbb`.

## Tests (write first)

`tests/hub/ui/test_theme.py`:
- `is_dark`: palette with `Window` `#f0f0f0` → `False`; `#2d2d2d` → `True`.
- Coverage: every `ATTENTION_COLOURS` value's `.name()` and every `WAITING_BG`, `RUNNING_BG`, `SUCCESS_BG`, `FAILED_BG` (lowercased) is a key of `DARK_BACKGROUNDS`; every dark value has `QColor(v).lightness() < 128`.
- `background(c, False) == c`; `background(c, True)` is the mapped colour; an unmapped colour is returned unchanged in dark.
- Distinct dark attention levels: the three mapped attention colours differ.

`tests/hub/ui/test_tree_model_roles.py`:
- Keep `test_header_band_is_the_base_colour_darkened` (default `QPalette()` has a light `Window`).
- New: palette with `Window` `#353535`, `Base` `#2a2a2a` → `header_band == QColor("#2a2a2a").lighter(135)`.
- New: with a dark application palette (fixture: save `QGuiApplication.palette()`, `QGuiApplication.setPalette(dark)`, restore at teardown) and `model.reset_palette_cache()`: a RED row's background is `QColor(DARK_BACKGROUNDS["#f9c9c9"])`; a Jenkins cell with `SUCCESS_BG` is the dark success colour. Existing light assertions stay unchanged.

`tests/hub/ui/test_footer.py`:
- New: `footer.setPalette(dark palette)`; `update_items` with a RED item → the label's stylesheet contains the dark red hex, not `#f9c9c9`. Existing light tests unchanged.

`tests/hub/ui/test_chrome.py`:
- `test_tint_is_darker_than_the_window_and_line_is_mid`: keep the light case; the dark case (`#2d2d2d`) now asserts the tint is lighter than the window (rename the test to cover both, e.g. `test_tint_differs_from_the_window_and_line_is_mid`). `test_stylesheets_carry_tint_and_line` and `test_window_applies_chrome_on_widgets_only` stay unchanged.
- New: dark palette with `Window` `#1e1e1e` (the Windows dark window colour) → `abs(tint.lightness() - QColor("#1e1e1e").lightness()) >= 15`; light palette `#f0f0f0` → `tint == QColor("#f0f0f0").darker(106)`.
