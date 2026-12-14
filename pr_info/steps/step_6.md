# Step 6 — `TableRow.build` marks build rows

## LLM prompt

Read `pr_info/steps/summary.md` and this file. Implement only this step with
TDD: tests in `tests/services/issue_timeline/test_render.py` first, then the
field. Run the checks, then commit once.

## WHERE

- `src/mcp_coder/services/issue_timeline/render.py`
- `tests/services/issue_timeline/test_render.py`

## WHAT

```python
@dataclass(frozen=True)
class TableRow:
    cells: Cells
    tooltip: str
    url: str | None
    children: tuple[TableRow, ...] = ()
    build: tuple[str, int] | None = None   # (job_path, number) of a build row; None otherwise
```

Docstring: add `build` to Attributes — "set on build rows only; other rows may
carry a ``url`` too, so the URL does not mark a build row".

## HOW

`_build_row` passes `build=(entry.build.job_path, entry.build.number)`. Period
and state-change rows keep the default `None`. Existing positional calls
`TableRow(cells, tooltip, url[, children])` stay valid.

## ALGORITHM

None.

## DATA

`TableRow.build: tuple[str, int] | None`.

## Tests

- a period's child build row and a top-level (unattached) build row carry
  `(job_path, number)`.
- period and state-change rows have `build is None`.
