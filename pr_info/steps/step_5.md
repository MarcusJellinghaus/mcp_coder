# Step 5 — App icon (window, taskbar)

Issue #1937, section 4 (app icon and the drawing data of the square and the mark). See
`pr_info/steps/summary.md`. The issue's "Drawing data" block is the source of every number
used here; copy the mark table from it.

## LLM prompt

> Read `pr_info/steps/summary.md`, this file `pr_info/steps/step_5.md`, and section 4 of
> issue #1937 (the "Drawing data" block). Implement step 5 only: a new module
> `hub/ui/icon.py` that draws the app icon (`AI` above `>_`, white mark, green `_`, on a
> near-black rounded square with a thin grey border) at 16, 20, 24, 32, 36, 48 and 256 px,
> each size drawn on its own, all in one `QIcon`; `hub/ui/app.py` uses it as window icon.
> Draw shapes only, no system font. Write the tests first, then the implementation. Finish
> with one commit containing tests and implementation, with all checks passing.

## WHERE

- New: `src/mcp_coder/hub/ui/icon.py`
- `src/mcp_coder/hub/ui/app.py` — `app.setWindowIcon(icon.app_icon())` instead of
  `tray.paint_icon(Attention.NONE, 0)`; drop imports that become unused
- New tests: `tests/hub/ui/test_icon.py`

## WHAT

```python
SQUARE = "#0c0c0c"; BORDER = "#6e6e6e"; APP_MARK = "#ffffff"; APP_CURSOR = "#3ddc84"
APP_SIZES = (16, 20, 24, 32, 36, 48, 256)

@dataclass(frozen=True)
class Mark:
    """Pixel geometry of the mark at one size (issue #1937 drawing data)."""
    a: tuple[int, int, int, int]        # x, y, w, h of the A
    stem: int
    bar: int
    gap: int                            # A to I
    gt: tuple[int, int, int, int]       # x, y, w, h of the >
    thickness: int                      # of the >
    cursor: tuple[int, int, int]        # x, w, h of the _

MARKS: dict[int, Mark]                  # 16, 20, 24, 32, 36, 48, 256

def paint_square(painter: QPainter, size: int) -> None: ...
def paint_mark(
    painter: QPainter, size: int, mark: QColor, cursor: QColor | None, gt_shift: int = 0
) -> None: ...
def app_pixmap(size: int) -> QPixmap: ...
def app_icon() -> QIcon: ...
```

`paint_mark` with `cursor=None` draws no `_` (the tray badge replaces it in step 6);
`gt_shift` moves the `>` left (step 6 uses 1).

## HOW

- `QPixmap(size, size)`, transparent fill, one `QPainter` per pixmap, `painter.end()` in `finally`.
- Pixel rectangles with `fillRect` (no antialiasing); polygons with antialiasing on.
- `app_icon()`: `QIcon()` plus `addPixmap(app_pixmap(s))` for every size in `APP_SIZES`.

## ALGORITHM

```
square: border b = max(1, round(size/32)); radius r = size*0.16
        rounded rect (0,0,size,size) in BORDER, rounded rect inset by b (radius r-b) in SQUARE
A (h < 18): stems at x and x+w-s (height h, from y+cut down), top bar (y, bar high),
        middle bar at y+round(0.55*h) (bar high); top corners cut by max(1, s//2)
A (h >= 18): polygon of the issue with m = x+w/2; crossbar at y+round(0.60*h),
        inset 0.20*w each side, 0.85*s thick
I: x = a.x + a.w + gap, same y, h, stem as A
> (h <= 11): for row i in range(h): fillRect(x + min(i, h-1-i) - shift, y+i, t, 1)
> (h > 11): antialiased polygon of the issue, moved left by shift
_: fillRect(cursor.x, gt.y + gt.h - cursor.h, cursor.w, cursor.h) in the cursor colour
```

## DATA

`app_icon()` → `QIcon` whose `availableSizes()` are exactly `APP_SIZES`.

## TESTS

- `tests/hub/ui/test_icon.py` (marker `hub_ui_integration`, like `test_tray.py`):
  - `app_icon().availableSizes()` == the 7 sizes, each square
  - `MARKS` has an entry per size in `APP_SIZES`
  - per size: corner pixel (0, 0) alpha below 64 (rounded corner; an antialiased rounded
    rectangle with radius 2.56 px at 16 px still partly covers that pixel, so exact full
    transparency is not required); pixel at the border (centre of the
    top edge) is `BORDER`; a pixel inside the square away from the mark is `SQUARE`
  - per size: a pixel in the middle of the `_` is `APP_CURSOR`; a pixel in the A's left
    stem (for h < 18) or in the I is `APP_MARK`
  - `app.py` sets the new icon: the window icon of `run_hub` has the 7 sizes (extend the
    existing check in `tests/hub/ui/test_app.py` if it inspects the icon, else skip)
- Slow / integration tests: `hub_ui_integration` — `tests/hub/ui/test_icon.py`.
