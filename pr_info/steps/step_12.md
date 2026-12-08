# Step 12 — Tree-wide cell delegate and taller rows

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_12.md`) only. Write the tests first, then the code. Run every check in the summary's "Checks" section, including the `hub_ui_integration` run, and fix failures. One commit.

## WHERE
- `src/mcp_coder/hub/ui/delegate.py`
- `src/mcp_coder/hub/ui/main_window.py`
- Tests: `tests/hub/ui/test_delegate.py` and imports of `InlineButtonDelegate`

## WHAT
- Rename `InlineButtonDelegate` → `CellDelegate` (signal `inline_clicked` unchanged).
- `CellDelegate.sizeHint(option, index) -> QSize` — height `option.fontMetrics.height() + _ROW_PADDING`, `_ROW_PADDING = 10`.
- `main_window._setup_tree`: `tree.setItemDelegate(self._delegate)` instead of the per-column `setItemDelegateForColumn`; keep `setUniformRowHeights(True)`.

## HOW
- Painting is unchanged: the inline button is drawn only when `INLINE_ACTION_ROLE` holds an `Action` (only Next Action cells return one).
- The row height comes from the size hint of every column, so a tree-wide delegate is required; the button keeps `cell height − 2`, so taller rows fix the clipped "g".

## ALGORITHM
```
def sizeHint(option, index):
    hint = super().sizeHint(option, index)
    return QSize(hint.width(), max(hint.height(), option.fontMetrics.height() + _ROW_PADDING))
```

## DATA
Row height ≈ font height + 10 px (scales with the font, so with zoom in step 17).

## Tests
- Row height (`tree.visualRect(index).height()`) ≥ `fontMetrics.height() + 8` for any column.
- Inline button rect height ≥ `fontMetrics.height() + 6`.
- `tree.itemDelegate()` is the `CellDelegate`; inline click still emits `inline_clicked`.

## Commit
`feat(hub): tree-wide cell delegate, taller rows`
