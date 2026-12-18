# Step 7 — Chart dialog: Status cell, glyphs, title elision, tooltips, done rows

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 7** from `pr_info/steps/step_7.md`: the chart shows a Status column with a chip, `◆` before critical-path rows and `✓` before done rows, elided titles with the full title and the state reason in a tooltip, and greyed done rows in the Done lane. Write the tests first, then the implementation. One commit.

## WHERE

- `src/mcp_coder/hub/ui/chart_dialog.py`
- `tests/hub/ui/test_chart_dialog.py`

## WHAT

```python
CRITICAL_MARK = "◆ "
DONE_MARK = "✓ "
TITLE_CHARS = 60
"""Title elision width in average character widths; the full title goes in the tooltip."""

def label_text(item: ChartItem, title: str | None = None) -> str:
    """Return ``[◆ |✓ ]{ref} {title}[ {progress}][  (cycle)]``; the status has its own column.

    ``title`` replaces ``item.title`` (the canvas passes the elided title).
    """
```

`ChartCanvas`:

- `_metrics()` sets `status_width` = the widest Status text + chip + padding (0 when no item has a status), and the label width from the elided labels.
- `paintEvent` draws, in addition to step 6:
  - the "Done" header when `layout.done_header` is set
  - the Status cell (chip square of 0.6 × font height + text, as `CellDelegate` draws it)
  - done rows in the greyed text colour (`QPalette.ColorRole.PlaceholderText`)
  - the label from `label_text(item, elided title)`, in the normal (not bold) font
- Titles are elided with `fm.elidedText(title, Qt.ElideRight, TITLE_CHARS * fm.averageCharWidth())`.
- `event()` handles `QEvent.Type.ToolTip`: `item_at` → `QToolTip.showText(pos, row_tooltip(item))`, else `QToolTip.hideText()`.

```python
def row_tooltip(item: ChartItem) -> str:
    """Return the full title, plus ``item.reason`` on a second line when set."""
```

The tooltip is where the state reason always appears: a one-step bar is usually too narrow for the in-bar reason (step 6).

## HOW

- Imports: `QToolTip`, `QHelpEvent`.
- No emoji. `◆` and `✓` are plain text. The offscreen fallback font lacks them: no glyph-rendering assertions.

## DATA

The canvas minimum width = label column + Status column + Done lane + steps.

## Tests (write first)

In `tests/hub/ui/test_chart_dialog.py` (`hub_ui_integration`):

1. `label_text` starts with `◆ ` for a critical-path item and with `✓ ` for a done item, includes `item.progress` when set, and no longer contains `item.status`.
2. `label_text(item, title="short…")` uses the given title.
3. The canvas minimum width grows when an item has a status (Status column).
4. A long title is elided in the label width (the canvas minimum width with a 300-char title is below its width with `TITLE_CHARS` average characters plus a margin), and a tooltip event over that row shows the full title.
5. A payload with a done item: `canvas.chart_layout.done_header` is set and the canvas paints without error (`canvas.grab()`).
6. `row_tooltip` of an item with `reason="waiting for #3"` contains the title and `waiting for #3`; without a reason it is the title only.
