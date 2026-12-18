# Step 6 — Chart dialog: state colours, critical-path outline, legend

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 6** from `pr_info/steps/step_6.md`: the chart fills bars by state, draws the critical path as a double outline with bold bar text, moves the cycle outline off orange, and updates the legend. Write the tests first, then the implementation. One commit.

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

def bar_font(item: ChartItem, font: QFont) -> QFont:
    """Return the font of the text inside ``item``'s bar: bold on the critical path."""
```

`ChartCanvas.paintEvent`, per bar:

- the fill from `colour_role`, plus `Qt.BrushStyle.BDiagPattern` stripes for "waiting"
- critical-path items: outer 4 px pen `critical_outer`, then inner 2 px pen `critical_inner` (inset)
- cycle items: the `cycle` outline
- `item.reason` inside the bar, in `bar_font(item, self.font())`, only when `QFontMetrics(bar_font(...)).horizontalAdvance(reason) + padding <= bar width`. When it doesn't fit (the usual case for a one-step bar), the reason is elided: left out of the bar. The row tooltip (step 7, `row_tooltip`) is where the reason always appears.

**Bold:** following the issue ("bold bar text"), only the text inside the bar is bold on the critical path; for now that text is the in-bar reason. The row label is **not** bolded: `◆` (step 7) marks the row in the label column.

`notes_html` legend:

- one swatch per state: in progress, waiting (striped), error / needs action, needs attention, done, other
- summary span
- "thick double outline, bold bar text, ◆ = critical path"
- arrows, dashed arrows, `(cycle)`
- the cycle outline swatch

Drop the slack and neutral entries.

## HOW

- Imports: `QFont`, `QFontMetrics`.
- No emoji. `◆` is plain text.
- `label_text` is not changed in this step.

## ALGORITHM (bar painting)

```
fill = colour(colour_role(item), dark); painter.fillRect(bar, fill)
if role == "waiting": painter.fillRect(bar, QBrush(colour("other", dark).darker(130), Qt.BDiagPattern))
if item.on_critical_path and not item.is_parent:
    pen(critical_outer, 4).drawRect(bar); pen(critical_inner, 2).drawRect(bar.adjusted(2, 2, -2, -2))
if item.in_cycle: pen(cycle, 2).drawRect(bar)
font = bar_font(item, self.font())
if item.reason and QFontMetrics(font).horizontalAdvance(item.reason) + padding <= bar.width():
    painter.setFont(font); drawText(bar, AlignCenter, item.reason); painter.setFont(self.font())
```

## DATA

`COLOURS` roles: progress, waiting, error, attention, done, other, summary, critical_inner, critical_outer, arrow, cycle, grid.

## Tests (write first)

`tests/hub/core/test_chart_layout.py`: replace the `colour_role` parametrisation. A parent gives `"summary"`; a node gives `item.state` for each of the six states; `on_critical_path` does not change the role. Update `test_colour_role_of_a_chain_epic`.

`tests/hub/ui/test_chart_dialog.py` (`hub_ui_integration`):

1. Every role returned by `colour_role` is in `COLOURS`, and `COLOURS["cycle"]` differs from `COLOURS["critical_outer"]`.
2. `bar_font(item, font).bold()` is `True` for a critical-path item and `False` otherwise; the input font is not changed.
3. The legend has a swatch per state in both light and dark; "slack" and "neutral" are gone; "bold bar text" and "critical path" are in the notes.
4. Update existing assertions on `COLOURS["critical"]`, the old legend texts and the old role list to the new roles.
