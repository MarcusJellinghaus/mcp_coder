# Step 1 — `ColumnSpec.filter_values` and the four filterable columns

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly.
> First run the precondition check below. Write the tests first, then the code. Run
> format, pylint, mypy and the fast pytest set; everything must pass. One commit.

## Precondition (first implement check of the issue)

1. `mcp__mcp-tools-py__run_pytest_check(extra_args=["-n", "0", "tests/hub/ui/test_qt_smoke.py"], markers=["hub_ui_integration"])`
   must report 1 passed (a skip means Qt is missing).
2. `mcp__mcp-tools-py__run_pytest_check(extra_args=["-n", "auto", "tests/hub/core/test_filters.py"])`
   must pass (proves `mcp_coder` imports).

If either fails: write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/hub/core/columns/base.py`
- `src/mcp_coder/hub/core/columns/basic.py`
- `src/mcp_coder/hub/core/columns/jenkins.py`
- `src/mcp_coder/hub/core/columns/pr.py`
- `docs/hub/architecture.md`
- New test: `tests/hub/core/columns/test_filter_values.py`

## WHAT

```python
# base.py — new last field of ColumnSpec (keyword default, after double_click)
filter_values: Callable[[RowView], Sequence[str]] | None = None
"""Values a column filter matches; ``""`` = no value ("(Blanks)"). ``None``: no filter."""

# basic.py
REPO_COLUMN   = ColumnSpec(..., filter_values=lambda row: (row.repo_name,))
STATUS_COLUMN = ColumnSpec(..., filter_values=lambda row: (_status_text(row),))
# ISSUE / TITLE / NEXT_ACTION: unchanged (None)

# jenkins.py
def jenkins_filter_values(row: RowView) -> tuple[str, ...]: ...
JENKINS_COLUMN = ColumnSpec(..., filter_values=jenkins_filter_values)

# pr.py
def _filter_values(row: RowView) -> tuple[str, ...]: ...
PR_COLUMN = ColumnSpec(..., filter_values=_filter_values)
```

## ALGORITHM

```
jenkins_filter_values(row):
    cell = row.cells.get(JENKINS_CELL)
    if cell is None: return ("",)
    return (cell.status, "waiting") if cell.waiting else (cell.status,)

pr _filter_values(row):
    cell = row.cells.get(PR_CELL)
    return tuple(flag.text for flag in cell.flags) if cell and cell.flags else ("",)
```

Repo / Status return the cell text, which is already `""` for an empty cell.

## DATA

- Every `filter_values` returns a non-empty `tuple[str, ...]`; `""` means "no value".
- Jenkins values are build results (`running`, `success`, `unstable`, `failure`,
  `aborted`, `not_built`, `unknown`) plus `waiting` — never `jenkins_text`
  (which contains the build number).

## Docs

`docs/hub/architecture.md` §3: in the "Column specs" row replace "(filter values: F8)"
with "`filter_values` (categorical columns, for the header filter)"; in the testing bullet
replace "filter values: F8" with "`filter_values`".

## Tests first (`tests/hub/core/columns/test_filter_values.py`)

Build rows with `tests.hub.conftest.make_row` and cells the way
`tests/hub/core/columns/test_jenkins.py` / `test_pr.py` do.

- `COLUMNS` with `filter_values` are exactly `{"repo", "status", "pr", "jenkins"}`.
- Repo: `("repo",)` for `make_row()`.
- Status: status name without `status-`; `("",)` for a row without status / reasons.
- Jenkins: no cell → `("",)`; `failure` → `("failure",)`; running + waiting →
  `("running", "waiting")`; values never contain `#`.
- PR: no cell → `("",)`; cell with no flags (number only) → `("",)`;
  flags `merge conflict`, `merged` → `("merge conflict", "merged")`.
