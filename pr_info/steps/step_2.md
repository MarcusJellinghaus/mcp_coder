# Step 2 — Render PR rows and the `PRs:` note

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) only.
Step 1 is done (`PrEvent`, `IssueTimeline.pr_error`). Write the tests first, then the code.
Run the project's checks and make exactly one commit.

## WHERE

- `src/mcp_coder/services/issue_timeline/render.py`
- `tests/services/issue_timeline/test_render.py`

## WHAT

```python
def _pr_who(row: PrEvent) -> str
def _row_url(row: TimelineRow) -> str | None
```

- `row_cells`: add an explicit `isinstance(row, PrEvent)` branch before the build fallback:
  `(_local(row.at), "", "", _pr_who(row), f"PR {row.ref} {row.kind}")`.
- `_pr_who`:
  - role `bot` → `"bot"`;
  - `opened` → `_human_who(row.author or None)`;
  - otherwise → `"human"`.

  The PR author is not the merger, and the query has no `mergedBy`.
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
- Parametrized `row_cells` test:
  - opened, human, author `alice` → Who `human · alice`, Details `PR #12 opened`;
  - opened, empty author → `human`;
  - merged, human, author `alice` → `human` (no author), Details `PR #12 merged`;
  - closed, human → `human`, Details `PR #12 closed`;
  - opened, role bot → `bot`;
  - cross-repo ref `o/other#3` → `PR o/other#3 opened`.

  Duration and Phase are `""` in every case.
- `table_rows`: a PR row has `url == tooltip == pr.url` and no children.
- `timeline_text`: the PR row's line ends with `f"  {pr.url}"`.
- `notes`, new parametrized cases:
  - `pr_error="PR lookup failed"` with rows → `["PRs: PR lookup failed"]`;
  - no rows with only `pr_error` → no `"no history"` line.
