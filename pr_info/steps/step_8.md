# Step 8 — "Open CI run" row action

Change 6 of the issue. See `pr_info/steps/summary.md`, section
"7. \"Open CI run\" action".

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_8.md`).
> Implement only this step, test first: add a second `Action`, `OPEN_CI_RUN`,
> to `src/mcp_coder/hub/core/actions/open_pr.py`, sharing the browser helper
> with `OPEN_PR`, and register it in `ACTIONS`. Run the project's checks for
> the changed modules and commit once.

## WHERE

- `src/mcp_coder/hub/core/actions/open_pr.py`
- `src/mcp_coder/hub/core/actions/__init__.py`
- Tests: `tests/hub/core/actions/test_open_pr.py` (plus any test that pins
  the full `ACTIONS` list or a row's menu entries)

## WHAT

```python
def _ci_run_url(row: RowView | None) -> str | None:
    """Return the CI target of a row whose PR cell has the ``CI failing`` flag, else ``None``."""

def _open_url(url: str | None, missing: str) -> ActionResult:
    """Open ``url`` in the browser; not-ok with ``missing`` when ``None``, or when no browser opened."""

OPEN_CI_RUN = Action(
    id="open_ci_run",
    label="Open CI run",
    order=105,
    scope="row",
    applies=_ci_applies,
    run=_open_ci,
)
```

`OPEN_PR`'s `_open` becomes `_open_url(_pr_url(row), "no PR")` (same
results and messages as today). `_open_ci` = `_open_url(_ci_run_url(row), "no failing CI run")`.
Update the module docstring to cover both actions.

## HOW

- Import `CI_FAILING` from `..assess.pr_cell` (added in step 5).
- `__init__.py`: import `OPEN_CI_RUN` and insert it right after `OPEN_PR`
  in `ACTIONS`.
- Works on issue rows and PR rows alike (both carry `PR_CELL`).

## ALGORITHM

```
cell = row.cells.get(PR_CELL) if row else None
if cell is None or no flag with text CI_FAILING: return None
if cell.head_sha is not None and cell.url: return f"{cell.url}/checks"   # open PR
return cell.ci_run_url          # branch-only row; None when unknown
```

`cell.head_sha` is set only on cells built from an open PR's health (issue
rows with an open PR, PR rows with a health). A merged-label row's
branch-only cell carries the remembered (merged) PR number but no
`head_sha`, so it falls back to `ci_run_url` instead of the merged PR's
`/checks`.

## DATA

`ActionResult(ok=True)`, or `ActionResult(ok=False, message=...)` for no
target / browser failure.

## Tests (write first)

- applies: PR cell with number + `CI failing` → true; with number but no
  `CI failing` → false; branch-only cell with `CI failing` and `ci_run_url`
  → true; branch-only with `CI failing` but no `ci_run_url` → false; no cell
  / no row → false.
- run: PR cell (with `head_sha`) → opens `<url>/checks`; branch-only →
  opens `ci_run_url`; browser failure → not ok with `could not open <url>`.
- branch-only cell with a remembered merged-PR number and url (no
  `head_sha`), `CI failing` and `ci_run_url` → targets `ci_run_url`, not
  `<merged PR url>/checks`.
- registration: `OPEN_CI_RUN in ACTIONS`, id, label, order 105, scope `row`.
- existing `OPEN_PR` tests stay green unchanged.
