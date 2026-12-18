# Step 9 — Chart dialog: fit to content, clamped to the screen

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 9** from `pr_info/steps/step_9.md`: the chart dialog opens at the size of its content, after the zoom is applied, clamped to the screen's available geometry; nothing is persisted. Write the tests first, then the implementation. One commit.

## WHERE

- `src/mcp_coder/hub/ui/chart_dialog.py`
- `tests/hub/ui/test_chart_dialog.py`

## WHAT

```python
def _fit_size(self) -> QSize:
    """Return the content size of the dialog, clamped to the available screen.

    Computed by hand: canvas minimum size, scroll-area frame and scroll-bar
    extent, layout margins and spacing, notes height at that width, the
    Show done checkbox and the button box.
    """
```

In `ChartDialog.__init__`, replace `self.resize(900, 600)` with `self.resize(self._fit_size())`, called **after** the zoom block (`apply_zoom`). Later zoom changes and Show done toggles don't refit.

## HOW

- Keep a reference to the scroll area (`self.scroll`).
- Bound: `default_geometry(self).size()` from `.layout` (available geometry minus the frame and title bar).
- `apply_zoom` sets the dialog font, and the canvas relays out on the font change (`ChartCanvas.changeEvent`). So `canvas.minimumSize()` already reflects the zoom when `_fit_size` runs.

## ALGORITHM

```
m = self.layout().contentsMargins(); spacing = self.layout().spacing()
frame = 2 * self.scroll.frameWidth()
bar = self.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent)
width = canvas.minimumWidth() + frame + bar + m.left() + m.right()
height = (canvas.minimumHeight() + frame + bar + notes.heightForWidth(width - m.left() - m.right())
          + show_done.sizeHint().height() + buttons.sizeHint().height() + 3 * spacing + m.top() + m.bottom())
return QSize(width, height).boundedTo(default_geometry(self).size())
```

The scroll-bar extent is added once in each direction, so a vertical scroll bar after height clamping never forces a horizontal one.

## DATA

`QSize` for the initial `resize`. No setting is stored.

## Tests (write first)

In `tests/hub/ui/test_chart_dialog.py` (`hub_ui_integration`; the offscreen screen is 800×800):

1. A small chart (chain of 3): the dialog's width ≥ the canvas minimum width, and its width and height are below 800. The canvas fits without a horizontal scroll bar (`dialog.scroll.horizontalScrollBar().maximum() == 0` after `show()`).
2. A large chart (about 40 rows, or a long chain of 15 steps): the dialog size is ≤ `default_geometry(dialog).size()`, so ≤ 800×800.
3. A later `apply_zoom(2.0)` doesn't change the dialog size.
