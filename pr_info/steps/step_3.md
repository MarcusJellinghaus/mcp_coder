# Step 3 — Row selectors: `select_active`, `select_kept_merged`

## LLM prompt
Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`: an issue with
an `ignore_status` label is picked by `select_active` only when open and assigned to me,
and its status label never makes it "merged" for `select_kept_merged`. Tests first, then
code. One commit.

## WHERE
- `src/mcp_coder/hub/core/rows/basic.py` — `select_active`
- `src/mcp_coder/hub/core/rows/merged.py` — `select_kept_merged`
- `tests/hub/core/rows/test_basic.py`, `tests/hub/core/rows/test_merged.py`

## WHAT
No new functions. Signatures unchanged.

## HOW
- Both use `ctx.labels.ignore_status_label(issue["labels"])` from step 2.
- `select_active`: in the loop over open issues, before the status logic.
- `select_kept_merged`: `merged_label` is `False` for such an issue; a remembered
  `last_pr_number` still picks it.
- Update the `select_active` docstring (one sentence for the new rule).

## ALGORITHM
```
# select_active, per open issue
if ctx.labels.ignore_status_label(issue["labels"]) is not None:
    if _assigned_to(issue, ctx.me): picked.add(key)
    continue
... existing status logic ...
picked.update(status_rows keys)            # unchanged

# select_kept_merged
merged_label = ignore_status_label(...) is None and info is merged
```

## DATA
Returns `set[IssueKey]` as before.

## Tests (write first)
- `select_active`: `Epic` at `status-01` assigned to me → picked; `Epic` at
  `status-08`-like non-default status unassigned → not picked; `Epic` assigned to me
  with no status label → picked; `Epic` listed in `status_rows` → picked.
- `select_kept_merged`: closed `Epic` at `status-99` seen active, no PR number → not
  picked; same with `last_pr_number` → picked.
