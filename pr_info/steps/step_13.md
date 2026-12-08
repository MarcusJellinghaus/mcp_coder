# Step 13 — Status chip

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_13.md`) only. Write the tests first, then the code. Run every check in the summary's "Checks" section, including the `hub_ui_integration` run, and fix failures. One commit.

## WHERE
- `src/mcp_coder/hub/core/columns/base.py` (`chip`), `columns/basic.py`
- `src/mcp_coder/hub/ui/tree_model.py` (`CHIP_ROLE`), `delegate.py`
- Tests: `tests/hub/core/columns/test_basic.py`, `tests/hub/ui/test_tree_model_roles.py`, `tests/hub/ui/test_delegate.py`
- Docs: `docs/hub/requirements.md` R-11, `docs/hub/data-model.md` (Status cell), `docs/hub/data-inventory/status-label.md`

## WHAT
- `ColumnSpec.chip: Callable[[RowView], str | None] | None = None`
- `STATUS_COLUMN`: `background=_none`, `chip=_status_chip` (`f"#{row.status.color}"` or `None`). Filter values and sort unchanged.
- `CHIP_ROLE: int = Qt.ItemDataRole.UserRole + 3` → `QColor` or `None`.
- `CellDelegate._paint_cell(painter, option, index, draw_text: Callable[[QPainter, QRect, QStyleOptionViewItem], None])` — shared by chip and link painting (step 14).

## HOW
- `_paint_cell`: `initStyleOption`; keep the text, set `opt.text = ""`; draw `CE_ItemViewItem` (background, selection, focus); then `draw_text` into the style's text rect (`SE_ItemViewItemText`).
- Chip: square of `round(fm.height() * 0.6)` px, vertically centred, 3 px from the text rect's left; text drawn after chip + 4 px gap (elided right).
- Attention tint now shows across the Status cell (no column background).

## ALGORITHM
```
paint(): colour = index.data(CHIP_ROLE)
  if colour: _paint_cell(..., draw = chip at left, then text shifted)
  elif inline action: existing path
  else: super().paint()
```

## DATA
`CHIP_ROLE` → `QColor`.

## Tests
- `STATUS_COLUMN.background(row) is None`; `chip` returns the label colour; no status → `None`.
- Model: `CHIP_ROLE` set on Status cells only; Status `BackgroundRole` equals the attention tint.
- Delegate paints without error into a `QImage` (smoke) and the chip size follows the font.

## Commit
`feat(hub): status label colour as a chip`
