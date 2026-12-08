# Step 3 — Tasks column (`TASKS_COLUMN`)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`:
> write `tests/hub/core/columns/test_tasks.py` first, then the column, its
> registration and the by-design updates of `test_basic.py` and
> `test_main_window.py`. Run pylint, pytest (fast unit tests, `-n auto`), mypy
> and lint-imports; format; one commit.

## Precondition

`src/mcp_coder/hub/core/assess/tasks.py` exports `TASKS` (step 2). If not,
write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- Create `src/mcp_coder/hub/core/columns/tasks.py`
- Modify `src/mcp_coder/hub/core/columns/__init__.py`
- Create `tests/hub/core/columns/test_tasks.py`
- Modify `tests/hub/core/columns/test_basic.py`
- Modify `tests/hub/ui/test_main_window.py`

## WHAT

Private render functions (pure functions of one `RowView`, like `columns/pr.py`):

```python
_MAX_LINES = 5
_MAX_CHARS = 80

def _text(row: RowView) -> str: ...            # "5 open / 12", "done / 12", ""
def _sort_key(row: RowView) -> tuple[int, int, int]: ...   # (1, open, total) / (0, 0, 0)
def _tooltip(row: RowView) -> str | None: ...   # "<qt>a<br>b" / None
def _none(row: RowView) -> str | None: ...      # no background

TASKS_COLUMN = ColumnSpec(
    id="tasks", header="Tasks", order=60, width=100,
    default_visible=False, parts=frozenset({ISSUE}),
    text=_text, sort_key=_sort_key, background=_none, tooltip=_tooltip,
)
```

## HOW

- Imports: `html`, `from ..assess.tasks import TASKS`,
  `from ..model import ISSUE, RowView`, `from .base import ColumnSpec`.
- Module docstring: reads only the `TASKS` cell; hidden by default (R-14,
  D-21); blanks sort `(0, 0, 0)` like PR / Jenkins (first ascending, last
  descending, since the tree sorts with `reverse=desc`); tooltip text comes from
  untrusted authors and is escaped.
- `columns/__init__.py`: import `TASKS_COLUMN` and append it after
  `NEXT_ACTION_COLUMN` in `COLUMNS`. No `filter_values`, no edit to `base.py`.

## ALGORITHM (tooltip)

```
cell = row.cells.get(TASKS)
if cell is None or not cell.open_items: return None
lines = [_cut(item) for item in cell.open_items[:_MAX_LINES]]
if (more := len(cell.open_items) - _MAX_LINES) > 0: lines.append(f"… {more} more")
return "<qt>" + "<br>".join(html.escape(line) for line in lines)
# _cut(t): t if len(t) <= 80 else t[:79] + "…"
```

## DATA

Text: `f"{open} open / {total}"`, `f"done / {total}"` when `open == 0`, `""`
without a cell.

## Tests (`tests/hub/core/columns/test_tasks.py`, write first)

Rows via `make_row(cells=CellMap({"tasks": TaskCount(...)}))`; call
`TASKS_COLUMN.text / .sort_key / .tooltip / .background` directly.

- spec: id `tasks`, header `Tasks`, order 60, `default_visible is False`,
  `parts == {"issue"}`, `double_click is None`.
- text: `5 open / 12`, `done / 12`, `""` without cell.
- sort: `sorted(rows, key=sort_key)` puts the blank first;
  `sorted(..., reverse=True)` puts it last; `(1, open, total)` orders by open
  count.
- tooltip: `None` without cell and when nothing is open; 5 items → 5 lines, no
  "more"; 7 items → 5 lines + `… 2 more`; a 100-char task → 80 chars ending in
  `…` (before escaping); `<b>x</b>` → `&lt;b&gt;x&lt;/b&gt;`; starts with
  `<qt>`, lines joined with `<br>`.
- background is `None`.

By-design updates:

- `test_basic.py`: append `"tasks"` to the expected id list; replace
  `assert all(column.default_visible for column in COLUMNS)` with
  `assert [c.id for c in COLUMNS if not c.default_visible] == ["tasks"]`.
- `test_main_window.py::test_column_chooser_lists_every_header_and_hides_columns`:
  replace `all(entry.isCheckable() and entry.isChecked() ...)` with
  `all(entry.isCheckable() for entry in entries)` and
  `[entry.isChecked() for entry in entries] == [c.default_visible for c in ORDERED_COLUMNS]`.
  (`hub_ui_integration`: skipped locally, runs in CI.)
