# Step 7 — Columns: `#` double-click, `for #N` tooltip, Author column

## LLM prompt

Read `pr_info/steps/summary.md`, then implement **this step only**
(`pr_info/steps/step_7.md`). Steps 1–6 are done. Write the tests first, then the code.
Run mypy, ruff and the pytest command below; all must pass. One commit.

## WHERE

- `src/mcp_coder/hub/core/columns/basic.py` (modify)
- `src/mcp_coder/hub/core/columns/author.py` (new)
- `src/mcp_coder/hub/core/columns/__init__.py` (register `AUTHOR_COLUMN` after `ASSIGNED_TO_COLUMN`)
- `tests/hub/core/columns/test_pr_row_columns.py` (new)

## WHAT

```python
# basic.py
ISSUE_COLUMN = ColumnSpec(..., double_click=(OPEN_ISSUE.id, OPEN_PR.id), ...)

FOR_ISSUES_TIP = "for"
def _title_tip(row: RowView) -> str:   # extended: adds "for #1631, #1640" when FOR_ISSUES is non-empty

# author.py
AUTHOR_COLUMN = ColumnSpec(
    id="author", header="Author", order=57, width=120, default_visible=False,
    parts=frozenset({PR.name, ME.name}),
    text=_text,                                  # row.cells.get(PR_AUTHOR) or ""
    sort_key=lambda row: _text(row).casefold(),
    background=_none,                            # from .pr
    tooltip=lambda row: _text(row) or None,
    filter_values=lambda row: (_text(row),),     # "" = (Blanks) on issue rows
)
```

## HOW

- `basic.py` imports `OPEN_PR` from `..actions.open_pr` and `FOR_ISSUES` from
  `..pr_rows`. `pr_rows` imports neither `columns` nor `publish`, so there is no cycle.
- `ISSUE_COLUMN`: `OPEN_ISSUE` no longer applies to PR rows (step 6), so the first
  applicable action on a PR row is `OPEN_PR`. The link text stays `#<number>`. The
  tooltip (`_issue_tip`) shows `row.url`, which is the PR url on a PR row.
- `_title_tip`: after the favourite lines, append
  `"for " + ", ".join(f"#{n}" for n in numbers)` when `row.cells.get(FOR_ISSUES)` is
  non-empty.

## ALGORITHM

```
lines = [row.title] + favourite lines (unchanged)
numbers = row.cells.get(FOR_ISSUES) or ()
if numbers: lines.append("for " + ", ".join(f"#{n}" for n in numbers))
return "\n".join(lines)
```

## DATA

New column id `author`, hidden by default; empty on issue rows.

## Tests (write first) — `tests/hub/core/columns/test_pr_row_columns.py`

- `ISSUE_COLUMN.double_click == ("open_issue", "open_pr")`.
- The Title tooltip of a PR row with `FOR_ISSUES=(1631,)` contains `for #1631`; with two
  numbers, `for #1631, #1640`; without the cell, no `for` line.
- Author column: a PR row shows its author (`me` for mine); an issue row shows `""`;
  `default_visible is False`; it is registered in `COLUMNS`.

## Checks

```
mcp__mcp-tools-py__run_pytest_check(markers=[<unit filter>], extra_args=["tests/hub/core/columns"])
mcp__mcp-tools-py__run_mypy_check
mcp__mcp-tools-py__run_ruff_check
mcp__mcp-tools-py__run_lint_imports_check
```
