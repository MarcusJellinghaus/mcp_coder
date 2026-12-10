# Step 5 — Dark text colours: footer message, log lines, filter glyph

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md` exactly. Write the tests first, then the code. Run mypy, ruff and `tests/hub/ui/test_footer.py`, `test_log_view.py`, `test_filter_header.py` with `markers=["hub_ui_integration"]`. Format, then make exactly one commit.

## WHERE

- `src/mcp_coder/hub/ui/footer.py`
- `src/mcp_coder/hub/ui/log_view.py`
- `src/mcp_coder/hub/ui/filter_header.py`
- Tests: `tests/hub/ui/test_footer.py`, `test_log_view.py`, `test_filter_header.py`

## WHAT

`footer.py`:

```python
MESSAGE_STYLE = "color: #c00000;"          # unchanged, light
DARK_MESSAGE_STYLE = "color: #ff6b6b;"     # new; add to __all__
def _message_style(dark: bool) -> str: ...
```

`log_view.py`:

```python
_WARNING_COLOURS = (QColor(Qt.GlobalColor.darkYellow), QColor("#e0c050"))  # (light, dark)
_ERROR_COLOURS = (QColor(Qt.GlobalColor.red), QColor("#ff6b6b"))           # (light, dark)
```

replacing `_WARNING_COLOUR` / `_ERROR_COLOUR`.

`filter_header.py`: remove `ACTIVE_COLOUR` (and from `__all__`); the filtered glyph's pen is `option.palette.color(QPalette.ColorRole.Link)`.

## HOW

- Footer: `__init__` sets `self.message.setStyleSheet(_message_style(is_dark(self.palette())))`; `update_items` (which already computes `dark` since step 4) sets the message style when it differs. So a footer re-render (step 6) also re-styles the message.
- Log: `LogListModel.data`, `ForegroundRole`, only for WARNING / ERROR lines, reads `is_dark(QGuiApplication.palette())` and picks from the pair. No cache, no reset: only those lines pay, and the list repaints itself on a palette change.
- Filter glyph: palette-derived, so it follows the theme without extra code; same link colour as the link cells.

## ALGORITHM

```
_message_style(dark): return DARK_MESSAGE_STYLE if dark else MESSAGE_STYLE
LogListModel.data ForegroundRole:
    if line.level >= ERROR: pair = _ERROR_COLOURS
    elif line.level >= WARNING: pair = _WARNING_COLOURS
    else: return None
    return pair[1] if is_dark(QGuiApplication.palette()) else pair[0]
```

## DATA

Unchanged return types (`str` stylesheet, `QColor | None`).

## Tests (write first)

`tests/hub/ui/test_footer.py`:
- Existing `test_message_is_red_...` keeps asserting `MESSAGE_STYLE` and `#c00000` (light test palette).
- New: `footer.setPalette(dark)`, `update_items(ITEMS)`, `show_message("boom")` → `footer.message.styleSheet() == DARK_MESSAGE_STYLE`.

`tests/hub/ui/test_log_view.py`:
- New: a WARNING and an ERROR line → light app palette gives the light colours; with a dark application palette (save / `setPalette` / restore fixture) the dark colours; an INFO line → `None` in both.

`tests/hub/ui/test_filter_header.py`:
- New: paint a filtered section's `CE_HeaderLabel` into a `QImage` with an option palette whose `Link` is `#ff00ff` and the column id in `style.active` → some pixel inside the glyph rect is magenta-ish (red > 200, blue > 200, green < 60; tolerant of anti-aliasing). Not filtered → no such pixel.
