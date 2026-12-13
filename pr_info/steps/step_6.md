# Step 6 — `PrCell.ci_run_url` / `notes` and the PR column tooltip

Change 5 (display part). See `pr_info/steps/summary.md`, section
"5. Tooltip-only data on `PrCell`".

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_6.md`).
> Implement only this step, test first: add `ci_run_url` and `notes` to
> `PrCell`, fill them on issue rows and PR rows through one helper
> `health_notes`, and render them in the PR column tooltip. Run the
> project's checks for the changed modules and commit once.

## WHERE

- `src/mcp_coder/hub/core/assess/pr_cell.py`
- `src/mcp_coder/hub/core/pr_rows.py`
- `src/mcp_coder/hub/core/columns/pr.py`
- Tests: `tests/hub/core/assess/test_pr_cell.py`, `tests/hub/core/test_pr_rows.py`,
  `tests/hub/core/columns/test_pr.py`

## WHAT

`pr_cell.py`:

```python
@dataclass(frozen=True)
class PrCell:
    ...
    ci_run_url: str | None = None
    notes: tuple[str, ...] = ()
    """Tooltip-only lines: alerts not checked, unchanged since."""

def health_notes(health: PrHealth, since: datetime | None) -> tuple[str, ...]:
    """Return the tooltip-only lines of a PR health."""
```

Lines:
- `alerts not checked: code scanning off or not accessible (HTTP <n>)` when
  `health.alerts_skipped is not None`;
- `unchanged since <since.astimezone():%Y-%m-%d %H:%M>` when `since` is set.

`columns/pr.py::_tooltip` lines, in order: url, `branch: …`,
`CI run: <ci_run_url>` (when set), one `<flag>: <source>` per flag, then
each note.

## HOW

- `PrCellContributor.contribute`: `since = memory.pr_unchanged_since if memory is not None else None`
  (the `memory` variable already exists). The open-PR cell gets
  `ci_run_url=health.ci_run_url`, `notes=health_notes(health, since)`. The
  branch-only cell gets `ci_run_url=health.ci_run_url`,
  `notes=health_notes(health, since=None)`: `pr_unchanged_since` is only
  updated while the issue has an open PR and is never cleared, so after a PR
  closed it still holds that PR's time. Only cells with an open PR show the
  age line (summary §3). Label-only cells (no health) get neither.
- `pr_rows._row`: pass the existing `memory` to `_pr_cell`;
  `_pr_cell(data, memory)` sets, with a health,
  `ci_run_url=health.ci_run_url` and
  `notes=health_notes(health, memory.pr_unchanged_since if memory else None)`.
- `columns/pr.py`: only `_tooltip` changes; text, filter values, sort and
  link stay the same.

## ALGORITHM

```
notes = []
if health.alerts_skipped is not None: notes.append(alerts line)
if since is not None: notes.append(f"unchanged since {since.astimezone():%Y-%m-%d %H:%M}")
return tuple(notes)
```

## DATA

`PrCell` gains two defaulted fields; equality changes only when the CI run,
the skipped status or the health itself changes (`since` is stable while the
health is equal).

## Tests (write first)

- `health_notes`: skipped 403 → alerts line; `None` → no line; `since` set →
  line built with `since.astimezone()` in the test too (no fixed timezone).
- Contributor: issue row with a PR and `RowMemory(pr_unchanged_since=T)` →
  cell has `ci_run_url` and both notes; branch-only cell with failing CI has
  `ci_run_url`; label-only cell has neither.
- Contributor: branch-only cell (failing CI, no PR) whose `RowMemory` still
  holds `pr_unchanged_since=T` from an earlier PR → no `unchanged since` line
  in `notes`.
- `pr_rows`: PR row with health and memory → same fields.
- `columns/test_pr.py`: tooltip contains `CI run: <url>` after the branch line
  and the notes after the flag lines; no `CI run:` line without a URL.
