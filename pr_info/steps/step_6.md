# Step 6 — Chart dialog: state colours, critical-path outline, Status cell, glyphs, legend, Show done

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 6** from `pr_info/steps/step_6.md`: the chart paints bars by state, the critical path as a double outline with bold text and `◆`, a Status column with a chip, done rows greyed with `✓`, and a Show done checkbox; the legend is updated. Write the tests first, then the implementation. One commit.

## WHERE

- `src/mcp_coder/hub/core/chart_layout.py` (`colour_role` only)
- `src/mcp_coder/hub/ui/chart_dialog.py`
- `tests/hub/core/test_chart_layout.py`
- `tests/hub/ui/test_chart_dialog.py`

## WHAT

Core:

```python
def colour_role(item: ChartItem) -> str:
    """Return "summary" for a parent, else the item's state."""
    return "summary" if item.is_parent else item.state
```

UI, `chart_dialog.py`:

```python
COLOURS = {   # role -> (light, dark)
    "progress":  ("#4a90d9", "#5fa8f0"),
    "waiting":   ("#b0b0b0", "#6e6e6e"),   # painted with a diagonal stripe pattern on top
    "error":     ("#d9534f", "#ef7a76"),
    "attention": ("#f0c419", "#d4a72c"),
    "done":      ("#c8e6c9", "#4f6f52"),
    "other":     ("#9e9e9e", "#7a7a7a"),
    "summary":   ("#424242", "#c8c8c8"),
    "critical_inner": ("#222222", "#101010"),
    "critical_outer": ("#e67e00", "#ffa040"),
    "arrow":     ("#555555", "#d0d0d0"),
    "cycle":     ("#8e44ad", "#c39bd3"),   # no longer orange
    "grid":      ("#e0e0e0", "#454545"),
}

CRITICAL_MARK = "◆ "
DONE_MARK = "✓ "
TITLE_CHARS = 60
"""Title elision width in average character widths; the full title goes in the tooltip."""

def label_text(item: ChartItem) -> str:
    """Return ``[◆ |✓ ]{ref} {title}[ {progress}][  (cycle)]``; the status has its own column."""

def shown_payload(payload: ChartPayload, show_done: bool) -> ChartPayload:
    """Return ``payload``, or a copy without done items when ``show_done`` is off."""
```

`ChartCanvas`:

- `_metrics()` sets `status_width` = the widest Status text + chip + padding (0 when no item has a status), and the label width from elided labels.
- `paintEvent` draws, in order:
  - the "Done" header when `layout.done_header` is set
  - the Status cell (chip square of 0.6 × font height + text, as `CellDelegate` draws it)
  - done rows in the greyed text colour (`QPalette.ColorRole.PlaceholderText`)
  - the bar fill from `colour_role`, plus `Qt.BrushStyle.BDiagPattern` stripes for "waiting"
  - critical-path items: outer 4 px pen `critical_outer`, then inner 2 px pen `critical_inner` (inset), and a bold font for the label
  - cycle items: the `cycle` outline
  - `item.reason` inside the bar only when `fm.horizontalAdvance(reason) + padding <= bar width`
- Titles are elided with `fm.elidedText(title, Qt.ElideRight, TITLE_CHARS * fm.averageCharWidth())`.
- `event()` handles `QEvent.Type.ToolTip`: `item_at` → `QToolTip.showText(pos, item.title)`, else `QToolTip.hideText()`.

`ChartDialog`:

- New `self.show_done = QCheckBox("Show done", self)`, checked by default, added above the buttons. `toggled` → `self.canvas.set_payload(shown_payload(self.payload, checked))`. Not persisted.
- `set_payload` keeps the full payload in `self.payload` and gives the canvas `shown_payload(...)`.
- `on_snapshot` passes `DONE_TITLES` to `chart_payload`.

`notes_html` legend:

- one swatch per state: in progress, waiting (striped), error / needs action, needs attention, done, other
- summary span
- "thick double outline, bold, ◆ = critical path"
- arrows, dashed arrows, `(cycle)`
- the cycle outline swatch

Drop the slack and neutral entries.

## HOW

- Imports: `QCheckBox`, `QToolTip`, `QFont`; `DONE_TITLES` from `..core.dependency_chart`.
- `open_dependency_chart` is unchanged (`set_payload` handles a reused dialog).
- No emoji. `◆` and `✓` are plain text.

## ALGORITHM (bar painting)

```
fill = colour(colour_role(item), dark); painter.fillRect(bar, fill)
if role == "waiting": painter.fillRect(bar, QBrush(colour("other", dark).darker(130), Qt.BDiagPattern))
if item.on_critical_path and not item.is_parent:
    pen(critical_outer, 4).drawRect(bar); pen(critical_inner, 2).drawRect(bar.adjusted(2, 2, -2, -2))
if item.in_cycle: pen(cycle, 2).drawRect(bar)
if reason fits: drawText(bar, AlignCenter, item.reason)
```

## DATA

`COLOURS` roles: progress, waiting, error, attention, done, other, summary, critical_inner, critical_outer, arrow, cycle, grid.

## Tests (write first)

`tests/hub/core/test_chart_layout.py`: replace the `colour_role` parametrisation. A parent gives `"summary"`; a node gives `item.state` for each of the six states; `on_critical_path` does not change the role. Update `test_colour_role_of_a_chain_epic`.

`tests/hub/ui/test_chart_dialog.py` (`hub_ui_integration`; no glyph-rendering assertions):

1. Every role returned by `colour_role` is in `COLOURS`, and `COLOURS["cycle"]` differs from `COLOURS["critical_outer"]`.
2. `label_text` starts with `◆ ` for a critical-path item and with `✓ ` for a done item, and includes `item.progress` when set.
3. The legend has a swatch per state in both light and dark; `slack` is gone.
4. Show done: the checkbox is checked by default. Unchecking it removes done items from `dialog.canvas.payload` and the Done lane (`canvas.chart_layout.done_header is None`); checking it restores them. `dialog.payload` keeps the done items throughout.
5. The canvas minimum width grows when an item has a status (Status column).
6. Update existing assertions on `COLOURS["critical"]` to the new roles.
