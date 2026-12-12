# Step 5 — Status sort includes the work-order position

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`.
> Step 2 (`WORK_ORDER` cell) is done. Write the tests first, then the
> implementation. Keep it minimal (KISS). Produce exactly one commit for this step.

## WHERE

- Modify: `src/mcp_coder/hub/core/columns/basic.py` (`_status_sort`)
- Tests modify: `tests/hub/core/columns/test_basic.py`
- Docs: `docs/hub/data-model.md` (`flow` row, ~line 248): the Status column sort is
  by `flow`, then prefix, then the work-order position (`LinkIndex.work_order`);
  rows without a position follow positioned rows of the same status

## WHAT

```python
def _status_sort(row: RowView) -> tuple[int, int, str, float]: ...
```

Import `WORK_ORDER` from `..assess.work_order`. Docstring: the last element is
`-position`, negated because the Status column sorts descending first
(`first_order="desc"`); every row without a position (PR rows included) gets
`float("-inf")`, so it follows positioned rows of the same status.

## ALGORITHM

```
cell = row.cells.get(WORK_ORDER)
last = -cell.order.position if cell is not None else float("-inf")
if status is None: return (0, 0, "", last)
if status.flow is None: return (2, 0, status.short, last)
return (1, status.flow, status.short, last)
```

## DATA

First (descending) click: by status, then `#1`, `#2` …, then rows without a
position in their previous relative order (stable sort). No multi-column sort.

## Tests (write first)

`test_basic.py`:

- update the expected Status sort keys of the render table (lines ~209–213) with
  a 4th element `float("-inf")`;
- new acceptance test: rows of one status with positions 2, 1, 3 plus two rows
  without a position (A before B) and a row of another status;
  `sorted(rows, key=STATUS_COLUMN.sort_key, reverse=True)` → the other status
  group in status order; within the shared status `#1, #2, #3`, then A, B
  (unchanged relative order).
