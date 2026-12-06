# Step 6 — Tree model: colours and tooltips

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_6.md`. Implement step 6
> only: tests first, then the code, then run all checks listed under "Rules for every
> step" in the summary (including the `hub_ui_integration` run). Produce exactly one
> commit.

## WHERE

- Modify `src/mcp_coder/hub/ui/tree_model.py`
- Create `tests/hub/ui/test_tree_model_roles.py`

## WHAT

```python
GREY = QColor(128, 128, 128)
ATTENTION_COLOURS: dict[Attention, QColor] = {
    Attention.YELLOW: QColor("#fff4c2"),
    Attention.RED: QColor("#f9c9c9"),
    Attention.DARK_RED: QColor("#e39a9a"),
}
ATTENTION_LEGEND = (
    "Row colour = attention: yellow (low), red (high), dark red (highest).\n"
    "The reasons are listed in each row's Next Action tooltip."
)

def _background(spec: ColumnSpec, row: RowView) -> QColor | None
def _foreground(spec: ColumnSpec, row: RowView) -> QColor | None
```

`data()` gains `BackgroundRole`, `ForegroundRole`, `ToolTipRole`; `headerData()` gains
`ToolTipRole` (the legend on the `next_action` column).

## HOW

- Background: the column's own colour first (`spec.background(row)`, e.g. the Status
  label colour) — so the Status cell keeps its label colour on a tinted row; else the
  attention tint of the row (`ATTENTION_COLOURS.get(row.attention)`); else `None`.
- Foreground (grey = text colour): `GREY` when `row.dimmed` or
  `row.stale & spec.parts` is non-empty; else `None`. Nothing else greys.
- Tooltip: `spec.tooltip(row)` (Status: label description; Next Action: why lines incl.
  Folder / Git / VS Code, attention reasons, selectors). Label-only group header:
  tooltip = `summary` on the title column.
- Busy rows need nothing here: `NEXT_ACTION_COLUMN.text` already returns `row.busy`.

## ALGORITHM

```
_background(spec, row): c = spec.background(row); return QColor(c) if c else ATTENTION_COLOURS.get(row.attention)
_foreground(spec, row): return GREY if row.dimmed or (row.stale & spec.parts) else None
```

## DATA

- Roles return `QColor | None` / `str | None`.

## Tests (write first, `hub_ui_integration`)

Model over the real `hub.core.columns.COLUMNS`, rows from `make_row` with a `StatusInfo`
from `make_catalogue()`:
- Status cell background = `#<label colour>`, tooltip = label description, also on a row
  with `attention=Attention.RED`; the other cells of that row carry the red tint.
- `stale=frozenset({"issue"})` greys Issue / Title / Status / Next Action, not Repo
  (`parts` empty); `dimmed=True` greys every cell; a plain row has no foreground.
- Next Action tooltip contains `"Folder: "` / `"Git: "` / `"VS Code: "` when the row's
  `why` has them; `busy="refreshing…"` shows in the Next Action cell and not in the
  Status cell; clearing `busy` in the next snapshot shows `next_action` again (and
  `dataChanged` was emitted).
- Header tooltip of the Next Action column = `ATTENTION_LEGEND`.
