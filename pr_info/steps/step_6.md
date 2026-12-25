# Step 6 — Tray icon with badge

Issue #1937, section 4 (tray icon, badge table, digit fonts). See
`pr_info/steps/summary.md`. The issue's "Drawing data" block is the source of the badge
table and the digit data (`F3X5`, `F4X6`, `F6X9`, `OUTLINE`); copy them verbatim.

## LLM prompt

> Read `pr_info/steps/summary.md`, this file `pr_info/steps/step_6.md`, and section 4 of
> issue #1937 (tray table, badge table, digit data). Implement step 6 only: `tray_icon`
> in `hub/ui/icon.py` draws the grey mark with a coloured badge in place of the `_`, at
> 16 to 36 px, and `tray.paint_icon` delegates to it with an unchanged signature. Step 5
> (`paint_square`, `paint_mark`, `MARKS`) must exist; if `hub/ui/icon.py` has no
> `paint_mark`, write one line to `pr_info/.blocked.txt` and stop. Write the tests first,
> then the implementation. Finish with one commit containing tests, implementation and
> the R-105 doc update, with all checks passing.

## WHERE

- `src/mcp_coder/hub/ui/icon.py` — tray drawing, digit data
- `src/mcp_coder/hub/ui/tray.py` — `paint_icon` body; drop `_ICON_SIZE`, `_MAX_SHOWN_COUNT`
  and the `ATTENTION_COLOURS` / `GREY` imports when unused; update the module docstring
- `docs/hub/requirements.md` — R-105: the tray icon is the grey mark; the badge shows the
  worst level (yellow dot; red / dark red with the count of red and dark-red rows, `9+`
  up to 24 px, `99+` from 32 px); the tooltip keeps the exact counts
- Tests: `tests/hub/ui/test_icon.py`, `tests/hub/ui/test_tray.py`

## WHAT

```python
TRAY_MARK = "#9a9a9a"; YELLOW = "#ffc83d"; RED = "#ff5f56"; DARK_RED = "#9b0000"
TRAY_SIZES = (16, 20, 24, 32, 36)
BADGE_COLOURS: dict[Attention, tuple[str, str]]   # level -> (fill, text): RED -> (RED, black),
                                                  # DARK_RED -> (DARK_RED, white); YELLOW -> (YELLOW, "")
F3X5, F4X6, F6X9: dict[str, str]                  # verbatim from the issue
OUTLINE: dict[str, list[tuple[Any, ...]]]          # verbatim from the issue

def badge_text(level: Attention, count: int, size: int) -> str | None:
    """Number shown in the badge; None for a dot or no badge."""

def tray_pixmap(level: Attention, count: int, size: int) -> QPixmap: ...
def tray_icon(level: Attention, count: int) -> QIcon: ...

# tray.py
def paint_icon(level: Attention, count: int) -> QIcon:
    return tray_icon(level, count)
```

## HOW

- `tray_pixmap`: `paint_square`, then `paint_mark(TRAY_MARK, cursor=None if badge else TRAY_MARK,
  gt_shift=1 if badge else 0)`, then the badge.
- Badge table per size (height, font, side padding 1 digit / more, dark gap) as a small
  dict keyed by size; bitmap fonts for 16/20/24, `OUTLINE` for 32/36.
- Bitmap glyph: one `fillRect` per `X`; glyph width = row length; 1 px between characters.
- Outline glyph: `QPainterPath` from M/L/C/E commands, scaled to (width - stroke,
  height - stroke), offset by stroke/2; pen width = stroke, `FlatCap`, `RoundJoin`,
  antialiasing on; the `1` is `round(0.6 * width)` wide; `+` is a 6 px wide cross with
  2 px arms, vertically centred.
- Larger requests (e.g. Retina) are scaled up by Qt from 36 px; nothing to do.

## ALGORITHM

```
badge_text: if level not in (RED, DARK_RED) or count <= 0: return None
            if size <= 24: return "9+" if count > 9 else str(count)
            return "99+" if count > 99 else str(count)
badge kind: NONE/unknown colour -> none (grey _); YELLOW -> dot; RED/DARK_RED -> dot if count 0 else number
dot: d = round(size*0.4) at the bottom right; dark gap = the dot shape in SQUARE, grown left/top by gap
number: w = max(text_w + 2*pad, width of the "0" badge); rect (size-w, size-h, w, h), radius 0.28*h;
        draw the gap shape (rect grown left/top by gap) in SQUARE, then the badge, then the text
        centred with integer division
```

## DATA

`tray_icon()` → `QIcon` with `availableSizes()` == `TRAY_SIZES`.

## TESTS

- `test_icon.py` (marker `hub_ui_integration`):
  - `badge_text`: `(RED, 5, 16) == "5"`, `(RED, 10, 24) == "9+"`, `(RED, 10, 32) == "10"`,
    `(DARK_RED, 100, 36) == "99+"`, `(RED, 0, 32) is None`, `(YELLOW, 7, 32) is None`,
    `(NONE, 7, 32) is None`
  - one pixmap test per tray state, at 24 and 32 px:
    - NONE (any count): the `_` pixel is `TRAY_MARK`; no badge colour in the bottom-right corner
    - YELLOW (count 0 and 7): centre of the dot is `YELLOW`
    - RED / DARK_RED count 0: centre of the dot is the level colour
    - RED count 3: a badge pixel in the right padding is `RED`, and the badge holds
      black pixels; DARK_RED count 3: `DARK_RED` and white pixels
    - `9+` at 24 px and `99+` at 32 px draw wider badges than a single digit
  - `tray_icon(...).availableSizes()` == `TRAY_SIZES`
- `test_tray.py`: `test_paint_icon_is_not_null` keeps passing; add that `paint_icon`'s
  sizes are `TRAY_SIZES`.
- Slow / integration tests: `hub_ui_integration` — `tests/hub/ui/test_icon.py`,
  `tests/hub/ui/test_tray.py`.
