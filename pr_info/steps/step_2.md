# Step 2 — Render PR rows and the `PRs:` note

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) only.
Step 1 is done (`PrEvent`, `IssueTimeline.pr_error`, the `row_cells` PR branch with
`_pr_who`). Write the tests first, then the code.
Run the project's checks and make exactly one commit.

## WHERE

- `src/mcp_coder/services/issue_timeline/render.py`
- `tests/services/issue_timeline/test_render.py`

## WHAT

```python
def _row_url(row: TimelineRow) -> str | None
```

- `_row_url`: `console_url(row.build)` for a `BuildEntry`, `row.url` for a `PrEvent`,
  `None` otherwise.
- `table_rows`: rows with a URL (builds, PRs) become `TableRow(cells, url, url)`, as
  `_build_row` does today. Periods and closes stay as they are.
- `timeline_text`: append `f"  {url}"` when `_row_url(row)` is set. This replaces the
  current `isinstance(row, BuildEntry)` check. Child build lines stay as they are.
- `notes()`:
  - add `f"PRs: {timeline.pr_error}"` after the GitHub / Jenkins lines;
  - the "no history" condition also requires `not timeline.pr_error`.
- Update the `TableRow.url` docstring: "Console page of a build row, or the PR page of a
  PR row; ``None`` for other rows."

## ALGORITHM

```
table_rows: for row in timeline.rows:
    if Period: as today (children via _build_row)
    elif (url := _row_url(row)): TableRow(row_cells(row, now), url, url)
    else: TableRow(cells, cells[4], None)          # close rows
timeline_text: line = join(cells); if (url := _row_url(row)): line += f"  {url}"
```

`_build_row` can call `_row_url` or stay as it is; keep whichever is shorter.

## DATA

PR `TableRow`: `cells` as above, `tooltip == url`, `url` = PR page, `children == ()`.

## Tests (`test_render.py`)

- Extend `_timeline(...)` with `pr_error: str | None = None` and pass it through. Use
  `PrEvent(T0, kind, ref, author, url, role)` rows.
- `table_rows`: a PR row has `url == tooltip == pr.url` and no children.
- `timeline_text`: the PR row's line ends with `f"  {pr.url}"`.
- `notes`, new parametrized cases:
  - `pr_error="PR lookup failed"` with rows → `["PRs: PR lookup failed"]`;
  - no rows with only `pr_error` → no `"no history"` line.
