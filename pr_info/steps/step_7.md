# Step 7 — PR column

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_7.md`.
> Steps 3, 4 and 6 must be done (`PR`, `PR_CELL`, action id `open_pr`); if
> not, write one line to `pr_info/.blocked.txt` and stop. TDD: write
> `tests/hub/core/columns/test_pr.py` first. Follow the style of
> `hub/core/columns/basic.py`. Run pylint, mypy, ruff, lint-imports, tach,
> vulture and the fast pytest run; all must pass. Format with
> `run_format_code`. One commit: "feat(hub): add PR column".

## WHERE

- new `src/mcp_coder/hub/core/columns/pr.py`
- `src/mcp_coder/hub/core/columns/__init__.py` (register)
- new `tests/hub/core/columns/test_pr.py`
- `tests/hub/core/columns/test_basic.py::test_registry_lists_columns_by_order`

## WHAT

```python
def _text(row: RowView) -> str: ...
def _tooltip(row: RowView) -> str | None: ...
def _sort_key(row: RowView) -> int: ...
def _none(row: RowView) -> str | None: ...       # background: attention tint shows

PR_COLUMN = ColumnSpec(
    id="pr", header="PR", order=45, width=200, default_visible=True,
    parts=frozenset({PR.name, ISSUE}),
    text=_text, sort_key=_sort_key, background=_none, tooltip=_tooltip,
    double_click="open_pr",
)
```

## HOW

- Reads only `row.cells.get(PR_CELL)` (pure function of `RowView`).
- `parts` makes the UI grey the cell when the `pr_health` fact is in error
  (`RowView.stale`), no extra code.
- Register in `COLUMNS` between `STATUS_COLUMN` and `NEXT_ACTION_COLUMN`.

## ALGORITHM

```
cell = row.cells.get(PR_CELL); if cell is None: text "" / tooltip None / sort 0
head = f"#{cell.number}" if cell.number else ""
text = " · ".join(part for part in (head, ", ".join(f.text for f in cell.flags)) if part)
tooltip = "\n".join([cell.url?, f"branch: {cell.branch}"?, *(f"{f.text}: {f.source}" for f in cell.flags)]) or None
sort_key = cell.number or 0
```

## DATA

- e.g. `"#518 · merge conflict, CI failing"`; `"CI failing"` (no PR);
  `"merged"` (status-99); `""` (no cell).

## Tests (`tests/hub/core/columns/test_pr.py`)

Rows from `make_row(cells=CellMap({"pr": PrCell(...)}))`, table-driven:

- text for: number + flags, number only, "CI failing" without number,
  "merged", no cell.
- tooltip: one `"<flag>: <source>"` line per flag plus the url; `None` without a cell.
- sort key: number, 0 without number / cell.
- `background` returns `None` for every case.
- `parts == {"pr_health", "issue"}`, `double_click == "open_pr"`, order 45.
- `test_registry_lists_columns_by_order`: `["issue", "title", "repo", "status", "pr", "next_action"]`.
