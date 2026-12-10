# Step 3 — `kept_merged` row selector

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` only (steps 1–2 are done: `RowMemory.seen_active_open` / `last_pr_number` exist and are written).
> Follow TDD: write the tests first, then the code. Run the code quality checks from `.claude/CLAUDE.md` (mypy, ruff, the targeted pytest run with the unit marker filter), format, and make exactly one commit.

## WHERE

- New: `src/mcp_coder/hub/core/rows/merged.py`
- `src/mcp_coder/hub/core/rows/__init__.py` (register)
- New: `tests/hub/core/rows/test_merged.py`
- `tests/hub/core/rows/test_basic.py` (`test_selector_specs` pin)

## WHAT

```python
KEPT_MERGED = "kept_merged"
"""Selector name; a kept row has it in ``row.selected_by`` and not ``active``."""

def is_kept_merged(row: RowView) -> bool:
    """Return whether the row is kept only because it was merged during this run."""

def select_kept_merged(
    issues: Mapping[IssueKey, IssueData],
    facts: Mapping[IssueKey, RowFacts],
    selected: Mapping[str, frozenset[IssueKey]],
    ctx: AssessContext,
) -> set[IssueKey]:
    """Pick closed issues this run saw open and active that were merged."""

KEPT_MERGED_SELECTOR = RowSelector(
    KEPT_MERGED, 110, frozenset({"active", "groups", "all"}), select_kept_merged
)
```

## HOW

- Imports:
  - `status_labels` from `mcp_coder.jenkins_operations.console_log`, as `rows/basic.py` does;
  - `MERGED_ID` from `..assess.next_action` (no import cycle: nothing under `assess/`, `sources/` or `cycles/` imports `rows`).
- Register it in `ROW_SELECTORS` right after `ACTIVE_SELECTOR`:

  ```python
  [ACTIVE_SELECTOR, KEPT_MERGED_SELECTOR, GROUP_MEMBERS_SELECTOR, ALL_OPEN_SELECTOR, FAVOURITES_SELECTOR]
  ```

- Module docstring:
  - "Merged" means the `merged` label, or the issue closed while a PR number was remembered.
  - Issues merged before the hub started have no marker and are not picked.
  - Kept rows are context rows.

## ALGORITHM

```
picked = set()
for key, issue in issues.items():
    memory = ctx.memory.get(key)
    if issue["state"] != "closed" or memory is None or not memory.seen_active_open: continue
    labels = status_labels(issue["labels"]); info = ctx.labels.status(labels[0]) if len(labels) == 1 else None
    if memory.last_pr_number is not None or (info is not None and info.internal_id == MERGED_ID): picked.add(key)
return picked
```

`is_kept_merged(row)`: `KEPT_MERGED in row.selected_by and "active" not in row.selected_by`.

## DATA

`set[IssueKey]`. Picked rows get `selected_by` containing `"kept_merged"` and become context rows (`assess_row` sets `context` when `"active"` is missing).

## Tests (write first)

Use `make_context(memory=..., labels=...)` and `make_issue(state=..., labels=...)` from `tests/hub/conftest.py`. The fixture catalogue (`make_catalogue`) has no `status-99`. Build one with a `merged` status the way `tests/hub/core/assess/test_pr_cell.py` does (its `_label("merged", S99, "human_action")` helper with `catalogue_from_config`).

- Picked:
  - closed, marker set, `last_pr_number=12`, label `status-01:created` (hand-made PR case);
  - closed, marker set, no PR, label `status-99:merged`.
- Not picked:
  - closed, no marker (merged before hub start);
  - closed, marker set, no PR, non-merged label (closed unmerged / not planned);
  - marker reset to `False` (dismissed / cleared);
  - open `status-99` with marker and PR (stays a normal `active` row).
- `run_selectors` in each of the `active`, `groups` and `all` scopes picks the kept key.
- `is_kept_merged`:
  - `("kept_merged",)` → True;
  - `("active", "kept_merged")` → False (closed session row);
  - `("active",)` → False.
- Update the `test_selector_specs` pin in `tests/hub/core/rows/test_basic.py`.
