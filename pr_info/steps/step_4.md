# Step 4 — Order column

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`.
> Steps 1–2 (`LinkIndex.work_order`, `WORK_ORDER` cell) are done. Write the tests
> first, then the implementation. Keep it minimal (KISS). Produce exactly one
> commit for this step.

## WHERE

- New: `src/mcp_coder/hub/core/columns/work_order.py` (pattern: `columns/tasks.py`)
- Modify: `src/mcp_coder/hub/core/columns/__init__.py` (import; `WORK_ORDER_COLUMN`
  right after `STATUS_COLUMN` in `COLUMNS`)
- Tests new: `tests/hub/core/columns/test_work_order.py`,
  `tests/hub/ui/test_work_order_column.py`
- Tests modify: `tests/hub/core/columns/test_basic.py`
- Docs: `docs/hub/data-model.md` §4.10 (`cells` row)

## WHAT

```python
def _text(row: RowView) -> str: ...                 # "#<position>" or ""
def _sort_key(row: RowView) -> tuple[int, int]: ... # (0, position); no cell (1, 0)
def _tooltip(row: RowView) -> str | None: ...       # lines joined by "\n"; None without lines

WORK_ORDER_COLUMN = ColumnSpec(
    id="work_order", header="Order", order=41, width=60, default_visible=True,
    parts=frozenset({ISSUE}), text=_text, sort_key=_sort_key,
    background=_none, tooltip=_tooltip,
)   # first_order defaults to "asc"; no filter_values
```

Imports: `WORK_ORDER` from `..assess.work_order`, `ISSUE`, `RowView` from
`..model`, `ColumnSpec` from `.base`, `_none` from `.pr` (as `tasks.py` does).
Module docstring: pure functions of one `RowView`, reading only the `WORK_ORDER` cell.

## ALGORITHM

```
cell = row.cells.get(WORK_ORDER); return None if cell is None
lines = []
if cell.dependents:
    transitive = f" · {cell.order.blocks_count} transitively" if cell.order.blocks_count > 0 else ""
    lines.append(f"blocks {', '.join(cell.dependents)}{transitive}")
if cell.order.on_critical_path: lines.append("on critical path")
if cell.blockers: lines.append(f"blocked by {', '.join(cell.blockers)}")
if cell.order.in_cycle: lines.append("in a dependency cycle")
return "\n".join(lines) or None
```

## DATA

- Text `#1`, `#2` …; empty for rows without a position (parents, lone children, PR rows).
- Ascending sort: positioned rows by position, then rows without one.

## Tests (write first)

`tests/hub/core/columns/test_work_order.py` (rows via
`make_row(cells=CellMap({WORK_ORDER.name: WorkOrderCell(...)}))`):

- text `#2`; no cell → `""`;
- sort key `(0, 2)`; no cell → `(1, 0)`; sorted ascending: `#1`, `#2`, then blanks;
- tooltip: all four lines; only applicable lines; no applicable line → `None`;
- tooltip of a 2-cycle row (one direct dependent, `blocks_count` 0, `in_cycle`):
  `"blocks #3"` and `"in a dependency cycle"`; `"0 transitively"` not in the text;
- spec: `order == 41`, `default_visible`, `first_order == "asc"`, `filter_values is None`.

`test_basic.py`:

- `test_default_visible_columns_by_order` and `test_registry_lists_columns_by_order`:
  `"work_order"` after `"status"`.

`tests/hub/ui/test_work_order_column.py` (`pytestmark = pytest.mark.hub_ui_integration`,
pattern `test_tasks_column.py`): with a saved `hub.json` table lacking a
`work_order` entry, the column is visible and the cell shows `#1` (DisplayRole).
