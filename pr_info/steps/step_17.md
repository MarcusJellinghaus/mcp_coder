# Step 17 — Zoom

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_17.md`) only. Write the tests first, then the code. Run every check in the summary's "Checks" section, including the `hub_ui_integration` run, and fix failures. One commit.

## WHERE
- New `src/mcp_coder/hub/ui/zoom.py`
- `src/mcp_coder/hub/ui/persistence.py` (`ZOOM_KEY`), `main_window.py`, `layout.py` (min width × zoom), `repo_dialog.py` (dialog font)
- Tests: new `tests/hub/ui/test_zoom.py`

## WHAT
```python
ZOOM_STEPS = (0.8, 0.9, 1.0, 1.1, 1.25, 1.5, 1.75, 2.0)
def step_zoom(level: float, direction: int) -> float        # next / previous step, clamped
def zoomed_font(base: QFont, level: float) -> QFont         # point size × level
class WheelZoomFilter(QObject):                              # Ctrl+wheel on the tree viewport
    def __init__(self, on_step: Callable[[int], None]) -> None
    def eventFilter(self, obj: QObject, event: QEvent) -> bool

ZOOM_KEY = "zoom"                                            # persistence.py

# main_window.py
self.zoom: float
self._base_widths: dict[str, float]                          # px at zoom 1.0, per column id
def set_zoom(self, level: float) -> None
```
- View menu: Zoom in (`Ctrl++`, `Ctrl+=`), Zoom out (`Ctrl+-`), Reset zoom (`Ctrl+0`).

## HOW
- `set_zoom`: font = `zoomed_font(app font, level)` on the tree and the footer; every non-Title column width = `round(base_widths[id] * level)` with `self._programmatic_resize` set (step 16's guard flag — header signals are not blocked, so the tree's own `columnResized` repaint and scroll-range update still run); `fit_title` with `TITLE_MIN_WIDTH * level`; schedule the existing debounced table save, which now also writes `ZOOM_KEY` (`notify=False`).
- Base widths: start from spec widths; after `restore_table` set `base = width / zoom`; a user resize of a non-Title column sets `base = new / zoom`. Never rescale current widths by a ratio.
- Startup: read `ZOOM_KEY` and apply the font before `restore_table`; restored widths are not rescaled.
- `reset_layout` (step 16) sets zoom to 1.0 first.
- `WheelZoomFilter` consumes Ctrl+wheel (returns `True`) so the tree does not scroll.
- Repos dialog: `RepoDialog` sets `zoomed_font(QApplication.font(), engine.settings.get(ZOOM_KEY, 1.0))`.
- Row height, inline button and chip follow the font (steps 12–13).

## ALGORITHM
```
set_zoom(level):
  self.zoom = level; font = zoomed_font(base_font, level)
  tree.setFont(font); footer.setFont(font)
  self._programmatic_resize = True
  try: for id, col in non-title columns: setColumnWidth(col, round(base[id] * level))
  finally: self._programmatic_resize = False
  fit_title(...); self._schedule_save()
```

## DATA
`hub.json`: `"zoom": <float>` next to `table` / `window`.

## Tests
- Ctrl+= / Ctrl+- / Ctrl+0 change the tree font point size; zoom in then out restores the exact original widths.
- Ctrl+wheel event zooms and is consumed.
- `tree.horizontalScrollBar().maximum()` changes after `set_zoom` changes the column widths (viewport narrower than the summed widths); `set_zoom` does not record its own resizes as user resizes (`_base_widths` unchanged).
- Zoom is saved only after the debounce; startup with saved zoom 1.25 and saved widths keeps the saved widths exactly.
- Reset layout returns to zoom 1.0.

## Commit
`feat(hub): zoom with Ctrl+=/-/0 and Ctrl+wheel`
