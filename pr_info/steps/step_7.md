# Step 7 — Details…: the "Jenkins log" section

## LLM prompt

Read `pr_info/steps/summary.md`, then implement **Step 7** as described in
`pr_info/steps/step_7.md`. Step 6 is done (`JenkinsCell.excerpt`). Write the tests
first, then the code. Only touch the files listed under WHERE. One commit for this
step.

## WHERE

- `src/mcp_coder/hub/core/diagnostics.py`
- `tests/hub/core/test_diagnostics.py`

## WHAT

```python
NO_LOG_MATCHES_TEXT = "no error, warning or decision lines"

def _jenkins_log_lines(row: RowView) -> list[str]:
    """Return the Jenkins log section; empty without an excerpt."""
```

`row_details_text(row)` appends `_jenkins_log_lines(row)` at the end; its docstring
names the new section.

## HOW

- Read only `row.cells.get(JENKINS_CELL)`; no section when the cell or its
  `excerpt` is `None`.
- Console URL from `console_url(row)` (`.actions.open_console`); omit the URL line
  when it is `None`.
- Text is already scrubbed by the source (step 5) — no second scrub.
- Timestamps are kept (full `match.text`).
- The diagnostics export (`build_diagnostics`) is not changed.

## ALGORITHM

```
cell = row.cells.get(JENKINS_CELL)
if cell is None or cell.excerpt is None: return []
lines = [f"Jenkins log (#{cell.number}, {cell.status}):"]
lines += [f"{m.line_number:>6}: {m.text}" for m in cell.excerpt.matches] or [f"  {NO_LOG_MATCHES_TEXT}"]
if cell.excerpt.total > len(matches): lines.append(f"  … {total - len(matches)} more")
if (url := console_url(row)): lines.append(f"  {url}")
```

## DATA

Example:

```
Jenkins log (#412, failure):
   123: [10:00:00] ERROR: Unexpected exception in workflow
   126: [10:00:00] TOML parse error: Cannot overwrite a value
  https://jenkins/job/x/412/console
```

## Tests (write first, in `test_diagnostics.py`)

- Row with a failure cell and a two-match excerpt → exact line list (attention,
  listed-because, then the section and the URL).
- `total` larger than the kept matches → `  … N more` line before the URL.
- Excerpt with no matches → `  no error, warning or decision lines` plus the URL.
- Existing `test_row_details_text_full` / `_plain` stay unchanged (no Jenkins cell).
